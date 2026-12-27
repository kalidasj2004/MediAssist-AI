"""Real local Handwritten Prescription Recognition service.

Pipeline:
1. EXIF orientation correction & resolution normalization.
2. Automatic prescription area cropping (removes dark/blank outer borders).
3. Deskew correction using ink-pixel minimum area rectangle.
4. Dual-variant preprocessing (never destroys faint pen strokes):
   - Variant A: Shadow-normalized grayscale (background division) + gentle denoise.
   - Variant B: Mild CLAHE contrast-enhanced grayscale.
5. Noise-filtered horizontal line segmentation (drops blank margins, specks,
   ruled lines, and full-page frames).
6. Local Microsoft TrOCR (`microsoft/trocr-small-handwritten`, English) with
   real token softmax confidence scores. If Variant A confidence < 0.65,
   automatically tests Variant B and keeps the higher-confidence readable output.
   Sanitizes known ViT/RoBERTa hallucination artifacts (e.g. `displaystyle`).
   Falls back automatically to Tesseract v5 LSTM (--oem 1 --psm 7) if PyTorch
   DLLs are unavailable.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

from app.services.ocr_service import get_tesseract_path

BASE_MODEL_NAME = "microsoft/trocr-small-handwritten"
FINETUNED_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "trocr-rx-finetuned"


def get_active_trocr_model_ref() -> tuple[str, bool]:
    """Use local fine-tuned prescription checkpoint if present; else base TrOCR."""
    if FINETUNED_MODEL_DIR.exists() and (FINETUNED_MODEL_DIR / "config.json").exists():
        return str(FINETUNED_MODEL_DIR), True
    return BASE_MODEL_NAME, False


MODEL_NAME = get_active_trocr_model_ref()[0]

_model_lock = threading.Lock()
_processor = None
_model = None
_torch_checked = False
_torch_available = False
_torch_block_reason: str | None = None

# Known TrOCR-small hallucination tokens emitted on blank/noisy/border crops
_OCR_ARTIFACT_RE = re.compile(
    r"\\+(?:begin|end)\s*\{[^}]*\}"
    r"|\b(?:displaystyle|operatorname|mathrm|mathcal|textbf|textit|aligned|begin|end|frac|left|right|quad|qquad|cdot|times|approx)\b"
    r"|\\+[A-Za-z]+"
    r"|[\{\}\[\]\$`^~_]+",
    re.IGNORECASE,
)


def _check_torch_available() -> bool:
    global _torch_checked, _torch_available, _torch_block_reason
    if _torch_checked:
        return _torch_available
    with _model_lock:
        if _torch_checked:
            return _torch_available
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
            _torch_available = True
            _torch_block_reason = None
        except Exception as exc:
            _torch_available = False
            _torch_block_reason = str(exc)
        _torch_checked = True
    return _torch_available


def get_htr_capabilities() -> dict:
    if cv2 is None:
        return {
            "available": False,
            "engine": None,
            "model": None,
            "loaded": False,
            "message": "OpenCV is not installed.",
        }
    if _check_torch_available():
        active_ref, is_finetuned = get_active_trocr_model_ref()
        label = (
            "TrOCR-Small (Fine-Tuned on Doctor's Handwritten Prescription BD)"
            if is_finetuned
            else "TrOCR-Small Handwritten (English pretrained base)"
        )
        return {
            "available": True,
            "engine": "OpenCV + Microsoft TrOCR (local CPU)",
            "model": active_ref if not is_finetuned else "trocr-rx-finetuned (local)",
            "finetuned": is_finetuned,
            "loaded": _model is not None,
            "message": (
                f"Local deep-learning handwriting recognition ({label}) "
                "is ready with dual-variant preprocessing. Always verify medicine names and "
                "dosages against the original prescription image."
            ),
        }
    if get_tesseract_path():
        return {
            "available": True,
            "engine": "OpenCV + Tesseract v5 LSTM (fallback)",
            "model": "Tesseract LSTM (--oem 1 --psm 7)",
            "loaded": True,
            "fallback_reason": _torch_block_reason,
            "message": (
                "PyTorch is unavailable on this machine; using OpenCV preprocessing "
                "+ line segmentation + local Tesseract v5 LSTM with real confidence scores."
            ),
        }
    return {
        "available": False,
        "engine": None,
        "model": None,
        "loaded": False,
        "message": "No local handwriting recognition engine is available.",
    }


def _load_trocr_model():
    global _processor, _model
    if _model is not None and _processor is not None:
        return _processor, _model
    with _model_lock:
        if _model is not None and _processor is not None:
            return _processor, _model
        import torch
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel

        active_ref, _ = get_active_trocr_model_ref()
        try:
            _processor = TrOCRProcessor.from_pretrained(active_ref, local_files_only=True)
            _model = VisionEncoderDecoderModel.from_pretrained(active_ref, local_files_only=True)
        except OSError:
            _processor = TrOCRProcessor.from_pretrained(BASE_MODEL_NAME)
            _model = VisionEncoderDecoderModel.from_pretrained(BASE_MODEL_NAME)
        _model.eval()
        torch.set_num_threads(max(1, min(4, torch.get_num_threads())))
        return _processor, _model


def _load_oriented_bgr(image_path: str) -> np.ndarray:
    """Load image while honoring phone camera EXIF rotation."""
    try:
        with Image.open(image_path) as pil_img:
            pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")
            rgb = np.array(pil_img)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    except Exception:
        bgr = cv2.imread(str(image_path))
        if bgr is None:
            raise ValueError("Could not read uploaded image.")
        return bgr


def _auto_crop_prescription(bgr: np.ndarray) -> tuple[np.ndarray, bool]:
    """Crop away obvious dark table backgrounds or wide empty margins around the paper."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    _, thresh = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return bgr, False

    largest = max(contours, key=cv2.contourArea)
    area = cv2.contourArea(largest)
    page_area = float(h * w)
    # Only crop if a clear bright sheet occupies between 25% and 93% of the photo
    if 0.25 * page_area < area < 0.93 * page_area:
        x, y, bw, bh = cv2.boundingRect(largest)
        pad_x = max(8, int(bw * 0.015))
        pad_y = max(8, int(bh * 0.015))
        x0, y0 = max(0, x + pad_x), max(0, y + pad_y)
        x1, y1 = min(w, x + bw - pad_x), min(h, y + bh - pad_y)
        if (x1 - x0) > w * 0.35 and (y1 - y0) > h * 0.35:
            return bgr[y0:y1, x0:x1], True
    return bgr, False


def _estimate_skew_angle(gray: np.ndarray) -> float:
    inv = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(inv > 0))
    if len(coords) < 300:
        return 0.0
    rect = cv2.minAreaRect(coords)
    angle = rect[-1]
    if angle < -45:
        angle = -(90 + angle)
    elif angle > 45:
        angle = 90 - angle
    else:
        angle = -angle
    return 0.0 if (abs(angle) < 0.6 or abs(angle) > 15.0) else float(angle)


def _normalize_illumination(gray: np.ndarray) -> np.ndarray:
    """Divide out uneven phone shadows/lighting while keeping pen strokes natural."""
    bg = cv2.GaussianBlur(gray, (0, 0), sigmaX=max(18, min(gray.shape[:2]) // 18))
    bg = np.clip(bg, 1, 255)
    normalized = cv2.divide(gray, bg, scale=245)
    return np.clip(normalized, 0, 255).astype(np.uint8)


def preprocess_handwritten_image(image_path: str, upload_folder: str) -> dict:
    if cv2 is None:
        raise RuntimeError("OpenCV (cv2) is required.")

    bgr = _load_oriented_bgr(image_path)
    bgr, was_cropped = _auto_crop_prescription(bgr)

    h, w = bgr.shape[:2]
    if w < 1000:
        scale = min(2.4, 1400.0 / max(w, 1))
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    elif w > 2200:
        scale = 1600.0 / float(w)
        bgr = cv2.resize(bgr, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    skew_angle = _estimate_skew_angle(gray)
    if abs(skew_angle) >= 0.6:
        gh, gw = gray.shape[:2]
        rot = cv2.getRotationMatrix2D((gw // 2, gh // 2), skew_angle, 1.0)
        gray = cv2.warpAffine(gray, rot, (gw, gh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    # Variant A: Shadow-normalized + gentle denoising (preserves natural cursive strokes)
    norm_gray = _normalize_illumination(gray)
    denoised = cv2.fastNlMeansDenoising(norm_gray, None, h=5, templateWindowSize=7, searchWindowSize=21)

    # Variant B: Mild CLAHE contrast enhancement for faint pen ink
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(denoised)

    # Adaptive mask strictly for line segmentation (never fed raw to TrOCR)
    adaptive = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 14
    )

    pre_dir = (Path(upload_folder) / "preprocessed").resolve()
    pre_dir.mkdir(parents=True, exist_ok=True)
    preview_filename = f"pre_{uuid.uuid4().hex}.png"
    preview_path = (pre_dir / preview_filename).resolve()
    cv2.imwrite(str(preview_path), denoised)

    steps = ["EXIF orientation correction"]
    if was_cropped:
        steps.append("Auto-cropped prescription area")
    steps.extend([
        "Resolution normalization",
        "Grayscale conversion",
        f"Deskew correction ({round(skew_angle, 1)}°)" if abs(skew_angle) >= 0.6 else "Deskew check (aligned)",
        "Shadow & lighting normalization",
        "Gentle denoising (stroke-preserving)",
        "Dual-variant CLAHE comparison",
    ])

    return {
        "variant_a_gray": denoised,
        "variant_b_gray": clahe,
        "adaptive_mask": adaptive,
        "preview_filename": preview_filename,
        "preview_path": str(preview_path),
        "skew_corrected_deg": round(skew_angle, 2),
        "steps_applied": steps,
    }


def _strip_long_horizontal_rules(adaptive_mask: np.ndarray) -> np.ndarray:
    """Remove thin notebook ruling lines so separate handwriting rows don't merge."""
    h, w = adaptive_mask.shape[:2]
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (max(40, w // 6), 1))
    detected_lines = cv2.morphologyEx(adaptive_mask, cv2.MORPH_OPEN, horiz_kernel, iterations=1)
    return cv2.subtract(adaptive_mask, detected_lines)


def segment_text_lines(variant_a: np.ndarray, variant_b: np.ndarray, adaptive_mask: np.ndarray) -> list[dict]:
    """Segment horizontal handwriting lines while rejecting specks, rules, and margins."""
    h, w = adaptive_mask.shape[:2]
    cleaned = _strip_long_horizontal_rules(adaptive_mask)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)))
    dilated = cv2.dilate(
        cleaned, cv2.getStructuringElement(cv2.MORPH_RECT, (max(28, w // 22), 4)), iterations=2
    )
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes = []
    min_h = max(18, h // 55)
    max_h = max(60, int(h * 0.28))
    min_w = max(55, w // 12)
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        # Skip tiny specks, ruled lines, full-page frames, or very tall non-line graphics
        if bh < min_h or bh > max_h or bw < min_w:
            continue
        if bw > w * 0.96 and bh > h * 0.80:
            continue
        # Ink density sanity check (skip blank/shadow boxes)
        roi_mask = cleaned[y : y + bh, x : x + bw]
        ink_ratio = float(np.count_nonzero(roi_mask)) / max(float(bw * bh), 1.0)
        if ink_ratio < 0.015 or ink_ratio > 0.65:
            continue
        boxes.append((x, y, bw, bh))

    if not boxes:
        return [
            {
                "x": 0, "y": 0, "w": w, "h": h,
                "crop_a": cv2.cvtColor(variant_a, cv2.COLOR_GRAY2RGB),
                "crop_b": cv2.cvtColor(variant_b, cv2.COLOR_GRAY2RGB),
            }
        ]

    boxes.sort(key=lambda b: (b[1], b[0]))
    merged: list[tuple[int, int, int, int]] = []
    for box in boxes:
        if not merged:
            merged.append(box)
            continue
        px, py, pw, ph = merged[-1]
        x, y, bw, bh = box
        overlap_y = max(0, min(py + ph, y + bh) - max(py, y))
        if overlap_y > 0.45 * min(ph, bh):
            nx, ny = min(px, x), min(py, y)
            merged[-1] = (nx, ny, max(px + pw, x + bw) - nx, max(py + ph, y + bh) - ny)
        else:
            merged.append(box)

    pad_x = max(12, w // 90)
    pad_y = max(8, h // 90)
    crops = []
    for x, y, bw, bh in merged[:20]:
        x0, y0 = max(0, x - pad_x), max(0, y - pad_y)
        x1, y1 = min(w, x + bw + pad_x), min(h, y + bh + pad_y)
        crops.append(
            {
                "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0,
                "crop_a": cv2.cvtColor(variant_a[y0:y1, x0:x1], cv2.COLOR_GRAY2RGB),
                "crop_b": cv2.cvtColor(variant_b[y0:y1, x0:x1], cv2.COLOR_GRAY2RGB),
            }
        )
    return crops


def _clean_ocr_artifacts(text: str) -> str:
    """Remove known TrOCR-small LaTeX/junk hallucination tokens without inventing text."""
    if not text:
        return ""
    cleaned = _OCR_ARTIFACT_RE.sub(" ", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;:-_|/\\")
    # Drop lines made only of 1-2 punctuation/non-word chars
    alpha_count = sum(1 for ch in cleaned if ch.isalpha())
    if alpha_count < 2:
        return ""
    return cleaned


def _recognize_line_trocr(crop_rgb: np.ndarray) -> dict:
    import torch

    processor, model = _load_trocr_model()
    pixel_values = processor(images=Image.fromarray(crop_rgb), return_tensors="pt").pixel_values
    with torch.no_grad():
        outputs = model.generate(
            pixel_values,
            max_new_tokens=48,
            no_repeat_ngram_size=3,
            return_dict_in_generate=True,
            output_scores=True,
        )
    seq = outputs.sequences[0]
    raw_text = processor.batch_decode([seq], skip_special_tokens=True)[0].strip()
    text = _clean_ocr_artifacts(raw_text)

    conf_score = None
    if outputs.scores and text:
        probs_list = [
            float(torch.softmax(step_logits[0], dim=-1)[int(tok_id)].item())
            for step_logits, tok_id in zip(outputs.scores, seq[1 : 1 + len(outputs.scores)])
        ]
        if probs_list:
            conf_score = round(sum(probs_list) / len(probs_list), 3)
    return {"text": text, "raw_text": raw_text, "confidence": conf_score}


def _recognize_line_tesseract_lstm(crop_rgb: np.ndarray) -> dict:
    tess_path = get_tesseract_path()
    if not tess_path:
        return {"text": "", "raw_text": "", "confidence": None}
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp_path = Path(tmp.name)
    tmp.close()
    try:
        Image.fromarray(crop_rgb).save(str(tmp_path), format="PNG")
        res = subprocess.run(
            [tess_path, str(tmp_path), "stdout", "--oem", "1", "--psm", "7", "tsv"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, check=False,
        )
    finally:
        tmp_path.unlink(missing_ok=True)
    if res.returncode != 0 or not res.stdout:
        return {"text": "", "raw_text": "", "confidence": None}
    words, confs = [], []
    for row in csv.DictReader(io.StringIO(res.stdout), delimiter="\t"):
        txt = (row.get("text") or "").strip()
        if txt:
            words.append(txt)
            try:
                c = float(row.get("conf", -1))
                if c >= 0:
                    confs.append(c / 100.0)
            except (TypeError, ValueError):
                pass
    raw_text = " ".join(words).strip()
    text = _clean_ocr_artifacts(raw_text)
    return {
        "text": text,
        "raw_text": raw_text,
        "confidence": round(sum(confs) / len(confs), 3) if (confs and text) else None,
    }


def _pick_best_variant(crop: dict, use_trocr: bool) -> dict:
    """Run Variant A (shadow-normalized); if confidence < 0.65, compare Variant B (CLAHE)."""
    recognizer = _recognize_line_trocr if use_trocr else _recognize_line_tesseract_lstm
    res_a = recognizer(crop["crop_a"])
    res_a["variant"] = "shadow_normalized"

    conf_a = res_a["confidence"] if res_a["confidence"] is not None else 0.0
    if res_a["text"] and conf_a >= 0.65:
        return res_a

    res_b = recognizer(crop["crop_b"])
    res_b["variant"] = "clahe_enhanced"
    conf_b = res_b["confidence"] if res_b["confidence"] is not None else 0.0

    if not res_a["text"] and res_b["text"]:
        return res_b
    if res_b["text"] and conf_b > conf_a + 0.03:
        return res_b
    return res_a


def recognize_handwritten_prescription(image_path: str, upload_folder: str) -> dict:
    pre = preprocess_handwritten_image(image_path, upload_folder)
    line_crops = segment_text_lines(pre["variant_a_gray"], pre["variant_b_gray"], pre["adaptive_mask"])
    use_trocr = _check_torch_available()

    recognized_lines, text_parts, confidences, valid_confs = [], [], [], []
    for idx, crop in enumerate(line_crops, start=1):
        res = _pick_best_variant(crop, use_trocr)
        if not res["text"]:
            continue
        recognized_lines.append(
            {
                "line_number": idx,
                "text": res["text"],
                "confidence": res["confidence"],
                "variant": res["variant"],
                "bbox": {"x": int(crop["x"]), "y": int(crop["y"]), "w": int(crop["w"]), "h": int(crop["h"])},
            }
        )
        text_parts.append(res["text"])
        confidences.append(res["confidence"])
        if res["confidence"] is not None:
            valid_confs.append(res["confidence"])

    avg_conf = round(sum(valid_confs) / len(valid_confs), 3) if valid_confs else None
    return {
        "extraction_method": "trocr_handwritten" if use_trocr else "opencv_tesseract_lstm",
        "model_name": MODEL_NAME if use_trocr else "Tesseract v5 LSTM (--oem 1 --psm 7)",
        "raw_text": "\n".join(text_parts),
        "line_confidences": confidences,
        "lines": recognized_lines,
        "line_count": len(recognized_lines),
        "avg_confidence": avg_conf,
        "preprocessed_filename": pre["preview_filename"],
        "preprocessed_path": pre["preview_path"],
        "skew_corrected_deg": pre["skew_corrected_deg"],
        "preprocessing_steps": pre["steps_applied"],
        "message": (
            f"Processed {len(recognized_lines)} segmented line(s) using dual-variant OpenCV "
            f"preprocessing and local {MODEL_NAME if use_trocr else 'Tesseract v5 LSTM'}. "
            "Verify every medicine name and dosage against the original prescription."
        ),
    }
