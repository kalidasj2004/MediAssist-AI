"""Unified Multi-Engine Local OCR Service for MediAssist AI.

Supports:
1. RapidOCR (ONNX Runtime running official PaddleOCR PP-OCR models locally on CPU).
   Note: Chosen because native `paddlepaddle` has no Windows Python 3.14 binary wheel;
   `rapidocr-onnxruntime` runs PaddleOCR detection/recognition models locally with zero
   external API calls and native Python 3.14 support.
2. Tesseract OCR v5.4.0 (existing local binary via subprocess).
3. Microsoft TrOCR (local fine-tuned handwriting checkpoint, delegated via handwriting_service).

Design guarantees:
- Common result structure across every engine:
  {engine, available, status, raw_text, lines: [{text, bbox, confidence}], avg_confidence, processing_time_sec, error}
- NEVER blindly concatenates outputs from multiple engines (prevents duplicate medicines).
- Preserves raw output from EVERY engine executed under `engine_outputs` for debugging/comparison.
- Automatic graceful fallback if any engine is unavailable or fails to load.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path

from app.services.ocr_service import get_tesseract_path

_rapid_lock = threading.Lock()
_rapid_engine = None
_rapid_checked = False
_rapid_available = False
_rapid_error: str | None = None


def _get_rapidocr_engine():
    """Lazy-load RapidOCR (PaddleOCR ONNX) once and reuse across requests."""
    global _rapid_engine, _rapid_checked, _rapid_available, _rapid_error
    if _rapid_checked:
        return _rapid_engine if _rapid_available else None
    with _rapid_lock:
        if _rapid_checked:
            return _rapid_engine if _rapid_available else None
        try:
            from rapidocr_onnxruntime import RapidOCR
            _rapid_engine = RapidOCR()
            _rapid_available = True
            _rapid_error = None
        except Exception as exc:
            _rapid_engine = None
            _rapid_available = False
            _rapid_error = str(exc)
        _rapid_checked = True
    return _rapid_engine if _rapid_available else None


def get_multi_ocr_capabilities() -> dict:
    """Report real availability of all local OCR engines without loading heavy models."""
    tess_path = get_tesseract_path()
    try:
        import rapidocr_onnxruntime  # noqa: F401
        rapid_installed = True
    except ImportError:
        rapid_installed = False

    return {
        "rapidocr_ppocr": {
            "available": rapid_installed,
            "label": "RapidOCR (PaddleOCR ONNX Runtime)",
            "local": True,
            "loaded": _rapid_engine is not None,
        },
        "tesseract": {
            "available": bool(tess_path),
            "label": "Tesseract OCR v5 (local)",
            "local": True,
            "path": tess_path,
        },
        "paddlepaddle_native": {
            "available": False,
            "reason": "No Windows binary wheel available for Python 3.14.",
        },
    }


def _group_boxes_into_lines(items: list[dict]) -> list[str]:
    """Sort OCR detections into natural top-to-bottom, left-to-right reading order lines."""
    if not items:
        return []

    enriched = []
    for it in items:
        box = it["bbox"]  # [[x0,y0],[x1,y1],[x2,y2],[x3,y3]]
        ys = [pt[1] for pt in box]
        xs = [pt[0] for pt in box]
        y_center = (min(ys) + max(ys)) / 2.0
        height = max(8.0, max(ys) - min(ys))
        enriched.append((y_center, min(xs), height, it["text"]))

    enriched.sort(key=lambda t: (t[0], t[1]))
    grouped: list[list[tuple]] = []
    for row in enriched:
        yc, x0, h, txt = row
        placed = False
        if grouped:
            ref_y = grouped[-1][0][0]
            ref_h = max(grouped[-1][0][2], h)
            if abs(yc - ref_y) <= ref_h * 0.55:
                grouped[-1].append(row)
                placed = True
        if not placed:
            grouped.append([row])

    lines = []
    for grp in grouped:
        grp.sort(key=lambda t: t[1])
        lines.append(" ".join(t[3].strip() for t in grp if t[3].strip()))
    return [ln for ln in lines if ln]


def _deskew_to_temp_if_needed(image_path: str) -> tuple[str, Path | None, float]:
    """Estimate skew using OpenCV ink-pixel minAreaRect; deskew to temp file only if 0.7° <= |angle| <= 12°.

    Preserves the original image untouched when upright. Returns (path_to_ocr, temp_path_or_None, angle_deg).
    """
    try:
        import cv2
        import numpy as np
        import tempfile
        from PIL import Image, ImageOps

        with Image.open(image_path) as im:
            oriented = ImageOps.exif_transpose(im).convert("RGB")
            arr_rgb = np.array(oriented)
        gray = cv2.cvtColor(arr_rgb, cv2.COLOR_RGB2GRAY)
        inv = cv2.bitwise_not(gray)
        _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if coords.shape[0] < 100:
            return image_path, None, 0.0
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.7 or abs(angle) > 12.0:
            return image_path, None, 0.0

        h, w = arr_rgb.shape[:2]
        mat = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
        rotated = cv2.warpAffine(
            arr_rgb, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
        tf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_path = Path(tf.name)
        tf.close()
        Image.fromarray(rotated).save(str(tmp_path), format="PNG")
        return str(tmp_path), tmp_path, round(float(angle), 2)
    except Exception:
        return image_path, None, 0.0


def run_rapidocr(image_path: str, auto_deskew: bool = True) -> dict:
    """Run local RapidOCR (PaddleOCR ONNX) returning the common OCR result structure."""
    t0 = time.perf_counter()
    engine = _get_rapidocr_engine()
    if engine is None:
        return {
            "engine": "rapidocr_ppocr",
            "available": False,
            "status": "unavailable",
            "raw_text": "",
            "lines": [],
            "avg_confidence": 0.0,
            "processing_time_sec": round(time.perf_counter() - t0, 3),
            "deskew_angle_deg": 0.0,
            "error": _rapid_error or "rapidocr-onnxruntime is not installed.",
        }

    ocr_path = str(image_path)
    tmp_deskew: Path | None = None
    deskew_angle = 0.0
    if auto_deskew:
        ocr_path, tmp_deskew, deskew_angle = _deskew_to_temp_if_needed(str(image_path))

    try:
        result, _elapse = engine(ocr_path)
    except Exception as exc:
        return {
            "engine": "rapidocr_ppocr",
            "available": True,
            "status": "failed",
            "raw_text": "",
            "lines": [],
            "avg_confidence": 0.0,
            "processing_time_sec": round(time.perf_counter() - t0, 3),
            "deskew_angle_deg": deskew_angle,
            "error": str(exc),
        }
    finally:
        if tmp_deskew is not None:
            tmp_deskew.unlink(missing_ok=True)

    items: list[dict] = []
    confs: list[float] = []
    for entry in (result or []):
        if len(entry) < 3:
            continue
        box, txt, conf = entry[0], str(entry[1] or "").strip(), float(entry[2] or 0.0)
        if not txt:
            continue
        items.append({"text": txt, "bbox": box, "confidence": round(conf, 4)})
        confs.append(conf)

    ordered_lines = _group_boxes_into_lines(items)
    raw_text = "\n".join(ordered_lines)
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
    return {
        "engine": "rapidocr_ppocr",
        "available": True,
        "status": "extracted" if raw_text else "no_text_found",
        "raw_text": raw_text,
        "lines": items,
        "avg_confidence": avg_conf,
        "processing_time_sec": round(time.perf_counter() - t0, 3),
        "error": None,
    }


def run_tesseract_ocr(image_path: str, psm: str = "4") -> dict:
    """Run local Tesseract v5 returning the common OCR result structure."""
    t0 = time.perf_counter()
    tess = get_tesseract_path()
    if not tess:
        return {
            "engine": "tesseract",
            "available": False,
            "status": "unavailable",
            "raw_text": "",
            "lines": [],
            "avg_confidence": 0.0,
            "processing_time_sec": round(time.perf_counter() - t0, 3),
            "error": "Tesseract OCR binary not found.",
        }

    try:
        proc = subprocess.run(
            [tess, str(image_path), "stdout", "--oem", "1", "--psm", str(psm)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if proc.returncode != 0:
            return {
                "engine": "tesseract",
                "available": True,
                "status": "failed",
                "raw_text": "",
                "lines": [],
                "avg_confidence": 0.0,
                "processing_time_sec": round(time.perf_counter() - t0, 3),
                "error": (proc.stderr or "").strip() or "Tesseract returned non-zero exit code.",
            }
        raw_text = (proc.stdout or "").strip()
        lines = [{"text": ln.strip(), "bbox": None, "confidence": None} for ln in raw_text.splitlines() if ln.strip()]
        return {
            "engine": "tesseract",
            "available": True,
            "status": "extracted" if raw_text else "no_text_found",
            "raw_text": raw_text,
            "lines": lines,
            "avg_confidence": None,
            "processing_time_sec": round(time.perf_counter() - t0, 3),
            "error": None,
        }
    except (subprocess.SubprocessError, OSError) as exc:
        return {
            "engine": "tesseract",
            "available": True,
            "status": "failed",
            "raw_text": "",
            "lines": [],
            "avg_confidence": 0.0,
            "processing_time_sec": round(time.perf_counter() - t0, 3),
            "error": str(exc),
        }


_GLUED_FIELD_RE = re.compile(
    r"(?:\b(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN)\d+(?:days?|weeks?|months?)\b|"
    r"\b\d+(?:mg|mcg|ml|g|tablets?|capsules?)(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN)\b|"
    r"\b\d+(?:days?|weeks?|months?)\d+(?:tablets?|capsules?|inhalers?)\b|"
    r"\b\d+(?:tablets?|capsules?)(?:after|before|with)\b)",
    re.IGNORECASE,
)


def _has_collapsed_spaces(text: str) -> bool:
    """Detect suspicious OCR output where inter-word spaces were dropped (e.g. merged fields/rows)."""
    if not text:
        return False
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return False
    # Structural prescription field gluing (e.g. "BD5days", "50mgOD", "5days10tablets", "30tabletsafter")
    if any(_GLUED_FIELD_RE.search(ln) for ln in lines):
        return True
    # An unbroken token >= 18 chars mixing BOTH letters AND digits is a strong sign of merged
    # medicine name + strength + form + duration (avoids false hits on long pure-letter brand words)
    long_merged = sum(
        1 for ln in lines
        for tok in ln.split()
        if len(tok) >= 18 and re.search(r"[A-Za-z]", tok) and re.search(r"\d", tok)
    )
    # Require >= 2 merged letter+digit tokens OR very low overall space ratio to avoid
    # switching away from a strong OCR pass because of a single glued brand+strength token.
    if long_merged >= 2:
        return True
    total_chars = sum(len(ln) for ln in lines)
    spaces = sum(ln.count(" ") for ln in lines)
    if total_chars >= 60 and (spaces / total_chars) < 0.07:
        return True
    return False


def _score_ocr_quality(res: dict) -> tuple[int, int, int, float, int]:
    """Compare OCR outputs structurally without concatenating (avoids duplicate medicines).

    Priority:
    1. Valid extracted text (>= 10 alnum chars)
    2. No collapsed-space merged tokens (critical structural check)
    3. Distinct word count (rewards properly separated words/fields)
    4. Engine average confidence (tie-breaker only — never sole selector)
    5. Total alphanumeric chars
    """
    txt = res.get("raw_text") or ""
    alnum = len(re.findall(r"[A-Za-z0-9]", txt))
    ok = 1 if res.get("status") == "extracted" and alnum >= 10 else 0
    not_collapsed = 0 if _has_collapsed_spaces(txt) else 1
    word_count = len(re.findall(r"\b[A-Za-z0-9]+\b", txt))
    conf = float(res.get("avg_confidence") or 0.0)
    return (ok, not_collapsed, word_count, conf, alnum)


def extract_with_multi_engine(
    image_path: str,
    primary_engine: str = "rapidocr_ppocr",
    verify_with_secondary: bool = True,
) -> dict:
    """Run primary local OCR engine, verify with preprocessed secondary engine when uncertain/merged.

    - Detects suspicious merged/space-collapsed OCR outputs even when confidence is high.
    - Runs deskewed, upscaled Tesseract v5 as secondary verifier when needed.
    - Never concatenates outputs (prevents duplicate medicines).
    - Preserves raw output from EVERY engine executed under `engine_outputs`.
    """
    engine_outputs: dict[str, dict] = {}
    selection_reason = "primary_selected"

    if primary_engine == "rapidocr_ppocr":
        primary = run_rapidocr(image_path)
        engine_outputs["rapidocr_ppocr"] = primary
        collapsed = _has_collapsed_spaces(primary.get("raw_text") or "")
        low_conf = (primary.get("avg_confidence") or 0.0) < 0.78
        needs_secondary = primary["status"] != "extracted" or collapsed or low_conf

        if verify_with_secondary and needs_secondary:
            # Preprocess with adaptive upscale + deskew + shadow normalization for Tesseract
            pre_path = None
            try:
                from app.services.report_extractor import preprocess_image_for_ocr
                pre_path = preprocess_image_for_ocr(image_path, mode="clean")
                secondary = run_tesseract_ocr(str(pre_path), psm="4")
            except Exception:
                secondary = run_tesseract_ocr(image_path, psm="4")
            finally:
                if pre_path is not None:
                    pre_path.unlink(missing_ok=True)
            engine_outputs["tesseract"] = secondary

            if _score_ocr_quality(secondary) > _score_ocr_quality(primary):
                selected = secondary
                selection_reason = (
                    "tesseract_selected_collapsed_spaces" if collapsed
                    else "tesseract_selected_low_conf" if low_conf
                    else "tesseract_fallback_primary_failed"
                )
            else:
                selected = primary
                selection_reason = "rapidocr_retained_after_verification"
        else:
            selected = primary
            selection_reason = "rapidocr_primary_clean"
    else:
        primary = run_tesseract_ocr(image_path, psm="4")
        engine_outputs["tesseract"] = primary
        collapsed = _has_collapsed_spaces(primary.get("raw_text") or "")
        if verify_with_secondary and (primary["status"] != "extracted" or collapsed):
            secondary = run_rapidocr(image_path)
            engine_outputs["rapidocr_ppocr"] = secondary
            if _score_ocr_quality(secondary) > _score_ocr_quality(primary):
                selected = secondary
                selection_reason = "rapidocr_fallback_selected"
            else:
                selected = primary
                selection_reason = "tesseract_retained_after_verification"
        else:
            selected = primary
            selection_reason = "tesseract_primary_clean"

    return {
        "selected_engine": selected["engine"],
        "selection_reason": selection_reason,
        "status": selected["status"],
        "raw_text": selected["raw_text"],
        "avg_confidence": selected.get("avg_confidence"),
        "processing_time_sec": selected.get("processing_time_sec"),
        "lines": selected.get("lines", []),
        "engine_outputs": engine_outputs,
    }
