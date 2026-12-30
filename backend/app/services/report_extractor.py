"""Automated Medical Report document storage, PDF/image reading, preprocessing & parsing.

Honesty guarantee:
- Digital PDFs are read directly with pypdf.
- Images and scanned documents use Pillow preprocessing + local Tesseract OCR when installed.
- If Tesseract is not installed on the machine, this module NEVER fabricates text; it clearly
  returns extraction_status='ocr_unavailable' so the UI informs the user safely.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from werkzeug.utils import secure_filename

from app.services.ocr_service import get_tesseract_path
from app.services.table_ocr_extractor import extract_table_rows_from_image

ALLOWED_REPORT_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
MAX_REPORT_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_IMAGE_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
}


class ReportFileError(ValueError):
    """Raised when an uploaded medical report fails validation."""


def validate_and_save_report(file_storage, upload_root: str) -> dict:
    """Validate PDF/JPG/JPEG/PNG content and save safely inside uploads/reports/."""
    if file_storage is None or not file_storage.filename:
        raise ReportFileError("Please select a medical report file (PDF, JPG, JPEG, or PNG).")

    original_name = secure_filename(file_storage.filename)
    if not original_name or "." not in original_name:
        raise ReportFileError("Invalid filename. Accepted types: PDF, JPG, JPEG, PNG.")

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_REPORT_EXTENSIONS:
        raise ReportFileError(
            "Unsupported file format. Please upload a PDF, JPG, JPEG, or PNG medical report."
        )

    file_storage.stream.seek(0, 2)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size == 0:
        raise ReportFileError("The uploaded file is empty.")
    if size > MAX_REPORT_BYTES:
        raise ReportFileError("The uploaded file exceeds the 10 MB limit.")

    reports_dir = (Path(upload_root) / "reports").resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)

    if ext == "pdf":
        header = file_storage.stream.read(5)
        file_storage.stream.seek(0)
        if header != b"%PDF-":
            raise ReportFileError("The uploaded file is not a valid PDF document.")
        save_ext = "pdf"
        mime_type = "application/pdf"
    else:
        try:
            with Image.open(file_storage.stream) as img:
                img_format = img.format
                img.verify()
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise ReportFileError("The uploaded file is not a valid or readable image.") from exc
        if img_format not in ALLOWED_IMAGE_FORMATS:
            raise ReportFileError("Image content does not match JPG or PNG format.")
        norm_ext, mime_type = ALLOWED_IMAGE_FORMATS[img_format]
        save_ext = "jpeg" if (ext == "jpeg" and img_format == "JPEG") else norm_ext
        file_storage.stream.seek(0)

    stored_filename = f"{uuid.uuid4().hex}.{save_ext}"
    target_path = (reports_dir / stored_filename).resolve()
    if reports_dir not in target_path.parents:
        raise ReportFileError("Invalid storage destination.")

    file_storage.save(str(target_path))
    return {
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "file_path": str(target_path),
        "mime_type": mime_type,
        "file_size_bytes": target_path.stat().st_size,
        "file_ext": save_ext,
    }


def _deskew_gray_array(arr):
    """Correct small document skew (0.5°–12°) using ink-pixel minimum area rectangle."""
    try:
        import cv2
        import numpy as np
        inv = cv2.bitwise_not(arr)
        _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if coords.shape[0] < 80:
            return arr
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.5 or abs(angle) > 12.0:
            return arr
        h, w = arr.shape[:2]
        mat = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
        return cv2.warpAffine(
            arr, mat, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
        )
    except Exception:
        return arr


def preprocess_image_for_ocr(image_path: str, mode: str = "contrast") -> Path:
    """Apply resolution-aware, deskewed, stroke-preserving preprocessing for medical OCR.

    - Honors EXIF phone orientation.
    - Upscales small screenshots/scans to ~2000–2200 px width so decimal points stay sharp.
    - Corrects small skew (0.5°–12°) automatically when OpenCV is available.
    - 'clean': shadow-normalized grayscale (OpenCV) or light autocontrast.
    - 'contrast': mild autocontrast + gentle sharpening for faded printed scans.
    - 'adaptive': Gaussian adaptive thresholding for uneven lighting / shadowed scans.
    """
    with Image.open(image_path) as img:
        oriented = ImageOps.exif_transpose(img)
        gray = ImageOps.grayscale(oriented)
        w, h = gray.size
        if w < 2000:
            scale = min(3.0, 2200.0 / max(w, 1))
            gray = gray.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

        if mode in ("clean", "adaptive"):
            try:
                import cv2
                import numpy as np
                arr = _deskew_gray_array(np.array(gray))
                if mode == "adaptive":
                    den = cv2.fastNlMeansDenoising(arr, h=7)
                    out_arr = cv2.adaptiveThreshold(
                        den, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
                    )
                    out_img = Image.fromarray(out_arr)
                else:
                    bg = cv2.GaussianBlur(arr, (0, 0), sigmaX=max(20, min(arr.shape[:2]) // 18))
                    bg = np.clip(bg, 1, 255)
                    norm = np.clip(cv2.divide(arr, bg, scale=248), 0, 255).astype(np.uint8)
                    out_img = Image.fromarray(norm)
            except Exception:
                out_img = ImageOps.autocontrast(gray, cutoff=0.5)
        else:
            contrasted = ImageOps.autocontrast(gray, cutoff=1)
            out_img = contrasted.filter(ImageFilter.SHARPEN)

        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_path = Path(tmp.name)
        tmp.close()
        out_img.save(str(tmp_path), format="PNG")
        return tmp_path


def _run_tesseract(image_path: str) -> dict:
    tesseract_path = get_tesseract_path()
    if not tesseract_path:
        return {
            "extraction_method": "ocr_unavailable",
            "extraction_status": "ocr_unavailable",
            "raw_text": "",
            "message": (
                "This appears to be an image or scanned report. Your document was saved safely, "
                "but automated OCR is currently unavailable on this server because local Tesseract OCR "
                "is not installed. Digital PDF reports are extracted automatically."
            ),
        }

    best_text = ""
    best_row_count = -1
    best_structured = None
    best_unparsed: list[str] = []
    best_columns: list[str] = []
    last_err = None
    for mode in ("clean", "contrast"):
        preprocessed_path = None
        try:
            preprocessed_path = preprocess_image_for_ocr(image_path, mode=mode)
            # Priority 1: Coordinate-based dynamic TSV table extraction (compare PSM 6 & PSM 4)
            tbl = None
            best_tbl_score = (-1, -1, -1.0)
            for psm in (6, 4):
                cand = extract_table_rows_from_image(preprocessed_path, psm=psm)
                if cand and cand["rows"]:
                    confs = [r["ocr_confidence"] for r in cand["rows"] if r.get("ocr_confidence") is not None]
                    avg_c = sum(confs) / len(confs) if confs else 0.0
                    sc = (len(cand["columns_detected"]), len(cand["rows"]), avg_c)
                    if sc > best_tbl_score:
                        best_tbl_score = sc
                        tbl = cand
            if tbl and tbl["rows"]:
                norm_rows = []
                for rr in tbl["rows"]:
                    tname = _normalize_ocr_test_name(rr["test_name"])
                    if not tname or _SKIP_LINE_RE.match(tname) or _METHODOLOGY_LINE_RE.match(tname):
                        continue
                    norm_rows.append(
                        {
                            "test_name": tname,
                            "value_raw": rr["value_raw"],
                            "unit": _normalize_ocr_unit(rr["unit"], tname),
                            "ref_text": _normalize_ocr_ref(rr["ref_text"]),
                            "lab_flag": rr["lab_flag"],
                            "confidence": rr["confidence"],
                            "ocr_confidence": rr["ocr_confidence"],
                            "extraction_status": rr["extraction_status"],
                            "verification_note": rr.get("verification_note"),
                            "raw_row_text": rr["raw_row_text"],
                        }
                    )
                if len(norm_rows) > best_row_count:
                    best_row_count = len(norm_rows)
                    best_structured = norm_rows
                    best_text = tbl["plain_text"]
                    best_unparsed = tbl["unparsed_rows"]
                    best_columns = tbl["columns_detected"]
                continue

            # Priority 2: Plain-text fallback ONLY when NO coordinate-based table was found
            if best_structured is not None:
                continue
            result = subprocess.run(
                [tesseract_path, str(preprocessed_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
            if result.returncode == 0:
                txt = (result.stdout or "").strip()
                row_cnt = len(extract_lab_rows_from_text(txt))
                if row_cnt > best_row_count or (row_cnt == best_row_count and len(txt) > len(best_text)):
                    best_row_count = row_cnt
                    best_text = txt
                    best_structured = None
            else:
                last_err = (result.stderr or "").strip() or "OCR error"
        except (subprocess.SubprocessError, OSError) as exc:
            last_err = str(exc)
        finally:
            if preprocessed_path is not None:
                preprocessed_path.unlink(missing_ok=True)

    if not best_text and last_err:
        return {
            "extraction_method": "ocr_image",
            "extraction_status": "failed",
            "raw_text": "",
            "message": f"OCR could not read this document: {last_err}",
        }

    if len(best_text) < 10:
        return {
            "extraction_method": "ocr_image",
            "extraction_status": "no_text_found",
            "raw_text": best_text,
            "message": "OCR finished, but very little readable text was detected. The scan quality may be too low.",
        }

    method_note = (
        f"coordinate-based table extraction ({', '.join(best_columns)})"
        if best_structured is not None
        else "dual-variant local OCR"
    )
    return {
        "extraction_method": "ocr_image_table" if best_structured is not None else "ocr_image",
        "extraction_status": "extracted",
        "raw_text": best_text,
        "structured_rows": best_structured,
        "columns_detected": best_columns,
        "unparsed_rows": best_unparsed,
        "message": (
            f"Extracted {best_row_count} test row(s) via {method_note}. "
            "Please review any uncertain values."
        ),
    }


def _render_pdf_page_to_png(file_path: str, page_index: int, dpi: int = 300) -> Path | None:
    """Render a single PDF page to a temporary high-resolution PNG using pypdfium2."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None
    pdf = pdfium.PdfDocument(str(file_path))
    try:
        if page_index < 0 or page_index >= len(pdf):
            return None
        page = pdf[page_index]
        scale = float(dpi) / 72.0
        bitmap = page.render(scale=scale)
        pil_img = bitmap.to_pil()
        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_path = Path(tmp.name)
        tmp.close()
        pil_img.save(str(tmp_path), format="PNG")
        return tmp_path
    finally:
        pdf.close()


def _ocr_single_page_image(image_path: str, tesseract_path: str) -> str:
    """Run local Tesseract OCR on a rendered PDF page using variable-layout PSM 4 then PSM 6."""
    best_txt = ""
    for mode in ("clean", "contrast"):
        pre_path = None
        try:
            pre_path = preprocess_image_for_ocr(image_path, mode=mode)
            for psm in ("4", "6"):
                proc = subprocess.run(
                    [tesseract_path, str(pre_path), "stdout", "--oem", "1", "--psm", psm],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                    check=False,
                )
                if proc.returncode == 0:
                    cand = (proc.stdout or "").strip()
                    if len(cand) > len(best_txt):
                        best_txt = cand
        except (subprocess.SubprocessError, OSError):
            continue
        finally:
            if pre_path is not None:
                pre_path.unlink(missing_ok=True)
    return best_txt


def extract_document_text(file_path: str, mime_type: str) -> dict:
    """Extract text from digital PDFs, scanned PDFs, hybrid mixed PDFs, or images.

    Per-page hybrid logic:
    - Uses native `pypdf` extraction when a page contains >= 25 alphanumeric characters
      (no duplicate OCR on digital pages).
    - Converts image-only/scanned pages to 300 DPI PNG via `pypdfium2` and runs local
      Tesseract v5 OCR while preserving exact page order.
    """
    if mime_type == "application/pdf":
        try:
            reader = PdfReader(str(file_path))
            num_pages = len(reader.pages)
        except Exception as exc:
            return {
                "extraction_method": "pdf_text",
                "extraction_status": "failed",
                "raw_text": "",
                "message": f"Could not read PDF contents: {exc}",
            }

        tesseract_path = get_tesseract_path()
        page_texts: list[str] = []
        pages_meta: list[dict] = []
        digital_count = 0
        ocr_count = 0

        for idx, page in enumerate(reader.pages):
            native = (page.extract_text() or "").strip()
            alnum_count = len(re.findall(r"[A-Za-z0-9]", native))
            if alnum_count >= 25:
                page_texts.append(native)
                pages_meta.append({"page": idx + 1, "method": "pdf_text", "chars": len(native)})
                digital_count += 1
                continue

            # Page has little/no embedded text -> treat as scanned image page
            if not tesseract_path:
                pages_meta.append({"page": idx + 1, "method": "ocr_unavailable", "chars": len(native)})
                if native:
                    page_texts.append(native)
                continue

            rendered = _render_pdf_page_to_png(file_path, idx, dpi=300)
            if rendered is None:
                pages_meta.append({"page": idx + 1, "method": "renderer_unavailable", "chars": len(native)})
                if native:
                    page_texts.append(native)
                continue

            try:
                ocr_txt = _ocr_single_page_image(str(rendered), tesseract_path)
            finally:
                rendered.unlink(missing_ok=True)

            if ocr_txt:
                page_texts.append(ocr_txt)
                pages_meta.append({"page": idx + 1, "method": "pdf_scanned_ocr", "chars": len(ocr_txt)})
                ocr_count += 1
            elif native:
                page_texts.append(native)
                pages_meta.append({"page": idx + 1, "method": "pdf_text", "chars": len(native)})
                digital_count += 1
            else:
                pages_meta.append({"page": idx + 1, "method": "no_text_found", "chars": 0})

        combined = "\n\n".join(t for t in page_texts if t.strip()).strip()
        if digital_count > 0 and ocr_count > 0:
            method = "pdf_hybrid"
            msg = f"Extracted {num_pages} PDF page(s) ({digital_count} digital text, {ocr_count} scanned OCR)."
        elif ocr_count > 0:
            method = "pdf_scanned_ocr"
            msg = f"Extracted {ocr_count}/{num_pages} scanned PDF page(s) via 300 DPI pypdfium2 + local Tesseract OCR."
        elif digital_count > 0:
            method = "pdf_text"
            msg = f"Text extracted automatically from {digital_count} digital PDF page(s)."
        elif not tesseract_path:
            return {
                "extraction_method": "ocr_unavailable",
                "extraction_status": "ocr_unavailable",
                "raw_text": combined,
                "page_count": num_pages,
                "pages": pages_meta,
                "message": (
                    "This PDF contains little or no selectable digital text (it looks like a scanned PDF). "
                    "Automated OCR for scanned PDFs requires local Tesseract OCR to be installed."
                ),
            }
        else:
            return {
                "extraction_method": "pdf_scanned_ocr",
                "extraction_status": "no_text_found",
                "raw_text": combined,
                "page_count": num_pages,
                "pages": pages_meta,
                "message": "No readable text found inside this PDF after scanning. Please upload a clearer document.",
            }

        return {
            "extraction_method": method,
            "extraction_status": "extracted",
            "raw_text": combined,
            "page_count": num_pages,
            "pages": pages_meta,
            "message": msg,
        }

    # Image file (JPG/JPEG/PNG)
    return _run_tesseract(file_path)


# ---------- Automatic Metadata & Laboratory Row Extraction ----------

_DATE_RE = re.compile(
    r"(?:report\s*date|collected\s*on|date\s*[:\-]?)\s*"
    r"(\d{1,2}[/\-][A-Za-z]{3,9}[/\-]\d{2,4}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})",
    re.IGNORECASE,
)
_FALLBACK_DATE_RE = re.compile(
    r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})\b"
)
_SKIP_LINE_RE = re.compile(
    r"^(test\s*name|investigation|parameter|analyte|result|observed\s*value|reference|"
    r"bio\.\s*ref|units?|page\s*\d+|end\s*of\s*report|signature|verified\s*by|printed|"
    r"patient\s*name|referred\s*by|sample\s*type|collected|lab\s*id|reg\.?\s*no|mrn|"
    r"phone|email|address|disclaimer|note\s*:|complete\s*blood\s*count|lipid\s*profile|"
    r"liver\s*function|kidney\s*function|renal\s*function|thyroid\s*profile|metabolic)",
    re.IGNORECASE,
)

# Common OCR unit normalization (preserves clinical meaning across Tesseract quirks)
_UNIT_TOKEN_RE = (
    r"(?:"
    r"[xX×]?\s*10[\^\*°%³⁶⁹⁴46937]*\s*/?\s*[pµμu][lL]"
    r"|million[^0-9\s]{0,3}c[oe]?mm"
    r"|mill[\s'/]*cumm"
    r"|mill/uL"
    r"|['‘`’/]*[ce][oe]?mm"
    r"|/mm3|/cumm|/uL|/µL|/pL|cells/uL|cells/cumm|lakhs/uL"
    r"|g[f/]?d[lL]|gm[f/]?d[lL]|g%"
    r"|mg/dL|mmol/L|mEq/L|uIU/mL|µIU/mL|μIU/mL|mIU/L|U/L|IU/L|ng/mL|pg/mL|nmol/L|mg/L|mcg/dL|ug/dL"
    r"|%|Se|f[lL]|p[gG]|mm/hr"
    r")"
)

_LAB_LINE_RE = re.compile(
    r"^(?P<name>[A-Za-z'‘`][A-Za-z0-9\s\(\)/\-+\.,%]{1,56}?)"
    r"(?:\s{2,}|\t+|\s*[:=]\s*|\s+(?=[+-]?\d))"
    r"(?P<val>(?:[+-]?\d+(?:,\d{3})*(?:\.\d+)?)|(?:[<>]=?\s*\d+(?:\.\d+)?))"
    rf"(?:\s+(?P<unit>{_UNIT_TOKEN_RE}))?"
    r"(?:\s*[\(\[]?\s*(?:ref(?:erence)?(?:\s*range)?\s*[:\-]?\s*)?(?P<ref>(?:<=|>=|<|>|≤|≥)?\s*[oO\d]+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:-|–|—|to)\s*[oO\d]+(?:,\d{3})*(?:\.\d+)?(?:/\d+(?:\.\d+)?)?)?)\s*[\)\]]?)?"
    r"(?:\s+(?P<flag>H|L|HIGH|LOW|CRITICAL|ABN|ABNORMAL))?\s*$",
    re.IGNORECASE,
)

# Standalone value-unit-ref line (for multi-line layouts like Urea -> Method: ... -> 27.6 mg/dL 16.6 - 48.5)
_VALUE_ONLY_LINE_RE = re.compile(
    r"^(?P<val>(?:[+-]?\d+(?:,\d{3})*(?:\.\d+)?)|(?:[<>]=?\s*\d+(?:\.\d+)?))"
    rf"\s+(?P<unit>{_UNIT_TOKEN_RE})"
    r"(?:\s+(?P<ref>(?:<=|>=|<|>|≤|≥)?\s*[oO\d]+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:-|–|—|to)\s*[oO\d]+(?:,\d{3})*(?:\.\d+)?(?:/\d+(?:\.\d+)?)?)?))?"
    r"(?:\s+(?P<flag>H|L|HIGH|LOW|CRITICAL|ABN|ABNORMAL))?\s*$",
    re.IGNORECASE,
)

# Loose fallback row matcher: NEVER drop a readable (name + value + known unit) row
# just because its trailing reference range column has OCR noise (e.g. "—-150-420", "= Male: 4.5-5.50", "$3.0-101 1", "11,").
_LOOSE_LAB_LINE_RE = re.compile(
    r"^(?P<name>[A-Za-z'‘`][A-Za-z0-9\s\(\)/\-+\.,%]{1,56}?)"
    r"(?:\s{1,}|\t+|\s*[:=]\s*)"
    r"(?P<val>[+-]?\d+(?:,\d{3})*(?:\.\d+)?)"
    rf"\s+(?P<unit>{_UNIT_TOKEN_RE})"
    r"(?:\s+(?P<tail>.+))?$",
    re.IGNORECASE,
)
_CLEAN_TAIL_RANGE_RE = re.compile(
    r"(?<![\$A-Za-z0-9])(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_METHODOLOGY_LINE_RE = re.compile(
    r"^(?:spectrophotometry|electrical\s+impedance|measured|calculated|"
    r"flow[\s\-]?cytometry|colorimetric|automated|microscopy|whole\s+blood)\b",
    re.IGNORECASE,
)
_METADATA_LINE_RE = re.compile(
    r"(?:\blab\s*no\.?|\bphone\s*no\.?|\bmob(?:ile)?\s*no\.?|\btel\s*no\.?|"
    r"\bregistration\s*date|\breport\s*released|\breport\s*status|"
    r"\bsample\s*collected|\bprinted\s*on|\bpowered\s*by\s*tcpdf|"
    r"\bend\s*of\s*report|\breferred\s*by|\bclient\s*:|"
    r"\bmedical\s+laboratory\s+technician|\bconditions\s+of\s+reporting|"
    r"\bresults\s+relate\s+only|\bdmlt\b|\bpage\s+\d+\s+of\s+\d+)",
    re.IGNORECASE,
)

_SECTION_HEADING_RE = re.compile(
    r"^(?:haematology|hematology|biochemistry|renal\s+function\s+test|"
    r"kidney\s+function\s+test|liver\s+function\s+test|lipid\s+profile|"
    r"thyroid\s+(?:profile|function)|complete\s+blood\s+count|"
    r"differential\s+wbc\s+count|absolute\s+differential|rbc\s+indices|"
    r"platelet\s+profile|urine\s+(?:analysis|routine)|serology|immunology)\b",
    re.IGNORECASE,
)


def _dedupe_double_token(token: str) -> str:
    """Fix TCPDF/FPDF fake-bold tokens rendered twice back-to-back (e.g. '7272' -> '72', 'HaemoglobinHaemoglobin' -> 'Haemoglobin')."""
    t = token.strip()
    if len(t) >= 4 and len(t) % 2 == 0:
        half = len(t) // 2
        if t[:half] == t[half:]:
            return t[:half]
    return t


def _clean_tcpdf_fake_bold(line: str) -> str:
    """Repair duplicated fake-bold phrases/numbers produced by TCPDF/FPDF generators."""
    s = line.strip()
    # Exact duplicated phrase before digits: "Glucose, RandomGlucose, Random 7272 mg/dL ..."
    m = re.match(r"^([A-Za-z][A-Za-z0-9,\s\(\)\-]{2,40}?)\1\s+(.*)$", s)
    if m:
        s = f"{m.group(1)} {m.group(2)}"
    # Deduplicate single tokens like "HaemoglobinHaemoglobin" or "7272" (skip years/10-digit phones)
    parts = []
    for tok in s.split():
        if re.match(r"^\d{6,}$", tok):
            parts.append(tok)
        elif re.match(r"^\d{4}$", tok) and tok[:2] != tok[2:]:
            parts.append(tok)
        elif re.match(r"^(?:19|20)\d{2}$", tok):
            parts.append(tok)
        else:
            parts.append(_dedupe_double_token(tok))
    return " ".join(parts)

# General OCR typo & abbreviation normalization (keeps (%) and (Abs) strictly distinct!)
_TEST_NAME_REPLACEMENTS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^hematrocrit$", re.I), "Hematocrit"),
    (re.compile(r"^ha?emoglobin$", re.I), "Hemoglobin"),
    (re.compile(r"^hb$", re.I), "Hemoglobin"),
    (re.compile(r"^hct$", re.I), "Hematocrit"),
    (re.compile(r"^rbc$", re.I), "RBC Count"),
    (re.compile(r"^wbc\s+court$", re.I), "WBC Count"),
    (re.compile(r"^total\s+count\s*\(\s*wbc\s*\).*$", re.I), "Total Count (WBC)"),
    (re.compile(r"^tlc$", re.I), "Total Leucocyte Count"),
    (re.compile(r"^plt$", re.I), "Platelet Count"),
    (re.compile(r"^platelets?$", re.I), "Platelet Count"),
    (re.compile(r"^pow$", re.I), "PDW"),
    (re.compile(r"^r\.?\s*d\.?\s*w\.?\s*[- ]?\s*cv$", re.I), "RDW-CV"),
    (re.compile(r"^r\.?\s*d\.?\s*w\.?\s*[- ]?\s*sd$", re.I), "RDW-SD"),
    (re.compile(r"^r\.?\s*dw\.?$", re.I), "RDW"),
    (re.compile(r"^p\.?\s*c\.?\s*v\.?$", re.I), "PCV"),
    (re.compile(r"^m\.?\s*c\.?\s*v\.?$", re.I), "MCV"),
    (re.compile(r"^m\.?\s*c\.?\s*h\.?$", re.I), "MCH"),
    (re.compile(r"^m\.?\s*c\.?\s*h\.?\s*c\.?$", re.I), "MCHC"),
    (re.compile(r"^neut$", re.I), "Neutrophils"),
    (re.compile(r"^lymph$", re.I), "Lymphocytes"),
]


def _normalize_ocr_test_name(raw_name: str) -> str:
    clean = re.sub(r"^['‘`\"•·]+", "", raw_name or "").strip(" :-\t.,")
    clean = re.sub(r"\s+", " ", clean)
    for pat, replacement in _TEST_NAME_REPLACEMENTS:
        if pat.match(clean):
            return replacement
    # Clean spacing inside "RDW- CV" -> "RDW-CV"
    clean = re.sub(r"-\s+", "-", clean)
    return clean


def _normalize_ocr_unit(raw_unit: str, test_name: str = "") -> str:
    u = (raw_unit or "").strip()
    if not u:
        return ""
    u_low = u.lower()
    if re.match(r"^[x×]?\s*10[\^\*°%³⁹⁴4937]*6\s*/?\s*[pµμu]l$", u_low):
        return "10⁶/µL"
    if re.match(r"^[x×]?\s*10[\^\*°%³⁹⁴4937]*\s*/?\s*[pµμu]l$", u_low):
        # Differentiate WBC/Platelet (10³/µL) vs Absolute Differential (10⁹/µL)
        if "(abs)" in test_name.lower() or "absolute" in test_name.lower():
            return "10⁹/µL"
        return "10³/µL"
    if re.match(r"^million[^0-9\s]{0,3}c[oe]?mm$", u_low) or "mill/cumm" in u_low:
        return "million/cmm"
    if re.match(r"^['‘`’/]*[ce][oe]?mm$", u_low):
        return "/cmm"
    if u_low in ("gfdl", "g/dl", "gm/dl"):
        return "g/dL"
    if u_low == "se":
        return "%"
    if u_low == "fl":
        return "fL"
    if u_low == "pg":
        return "pg"
    return u


def _normalize_ocr_ref(raw_ref: str) -> str:
    r = (raw_ref or "").strip()
    if not r:
        return ""
    # Fix OCR letter 'o'/'O' used as zero in ranges like "o-1" -> "0-1"
    r = re.sub(r"(?<![A-Za-z])[oO](?=\s*[\-–—.]|\d|$)", "0", r)
    return r.strip()


def extract_report_metadata(raw_text: str) -> dict:
    """Extract report date, lab name, patient age/sex, and fasting status if present."""
    meta = {
        "report_date": None,
        "lab_name": None,
        "patient_age": None,
        "patient_sex": None,
        "fasting_status": "unknown",
    }
    if not raw_text:
        return meta

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]

    # Lab name from first few header lines
    for ln in lines[:6]:
        if re.search(r"\b(lab|labs|laboratory|diagnostics?|pathology|hospital|clinic|medical\s+center)\b", ln, re.I):
            if len(ln) <= 80:
                meta["lab_name"] = ln
                break

    # Report date
    m = _DATE_RE.search(raw_text) or _FALLBACK_DATE_RE.search(raw_text)
    if m:
        meta["report_date"] = m.group(1).strip()

    # Age & Sex (supports "Age: 34 Years", "Age/Sex: 34 Y / Female", or "[ 22 Years / Male ]")
    m_age = re.search(r"\bage\s*(?:/\s*(?:sex|gender))?\s*[:\-]?\s*(\d{1,3})\s*(?:y|yrs?|years?)?", raw_text, re.I)
    if not m_age:
        m_age = re.search(r"\b(\d{1,3})\s*(?:years?|yrs?)\s*/\s*(?:male|female|m|f)\b", raw_text, re.I)
    if m_age:
        age = int(m_age.group(1))
        if 0 <= age <= 120:
            meta["patient_age"] = age

    if re.search(r"\b(female|sex\s*[:\-]?\s*f)\b", raw_text, re.I):
        meta["patient_sex"] = "Female"
    elif re.search(r"\b(male|sex\s*[:\-]?\s*m)\b", raw_text, re.I):
        meta["patient_sex"] = "Male"

    if re.search(r"\b(fasting)\b", raw_text, re.I) and not re.search(r"\bnon[\s\-]?fasting\b", raw_text, re.I):
        meta["fasting_status"] = "fasting"
    elif re.search(r"\b(non[\s\-]?fasting|post[\s\-]?prandial|ppbs)\b", raw_text, re.I):
        meta["fasting_status"] = "non-fasting"

    return meta


def _normalize_flag(flag_raw: str | None) -> str | None:
    if not flag_raw:
        return None
    f = flag_raw.strip().upper()
    if f in ("H", "HIGH"):
        return "H"
    if f in ("L", "LOW"):
        return "L"
    if f in ("CRITICAL", "ABN", "ABNORMAL"):
        return f
    return None


def extract_lab_rows_from_text(raw_text: str) -> list[dict]:
    """Automatically identify test names, values, units, ranges, lab flags & confidence.

    Handles:
    - Single-line rows (CBC, Biochemistry, LFT, KFT, etc.)
    - Multi-line rows with Method:/Sample: lines in between (e.g. Urea -> Method -> 27.6 mg/dL 16.6 - 48.5)
    - TCPDF/FPDF fake-bold duplicate tokens (e.g. HaemoglobinHaemoglobin, 7272 -> 72)
    - Multiple laboratory sections on the same page or across pages
    - Filters out Lab No., Phone No., dates, signatures & footer metadata
    """
    rows: list[dict] = []
    seen_idx: dict[str, int] = {}
    if not raw_text:
        return rows

    pending_name: str | None = None

    def _add_row(raw_name: str, val: str, raw_unit: str, raw_ref: str, flag: str | None) -> None:
        name = _normalize_ocr_test_name(raw_name)
        unit = _normalize_ocr_unit(raw_unit, name)
        ref = _normalize_ocr_ref(raw_ref)
        if len(name) < 2 or name.isdigit():
            return
        if re.match(r"^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$", val):
            return
        # Reject long phone/ID numbers with no unit and no reference range
        if not unit and not ref and re.match(r"^\d{7,}$", val.replace(",", "")):
            return

        clean_num = bool(re.match(r"^[+-]?\d+(?:,\d{3})*(?:\.\d+)?$", val))
        if clean_num and unit and ref:
            confidence = "high"
        elif clean_num and (unit or ref):
            confidence = "medium"
        else:
            confidence = "low"

        dedup_key = re.sub(r"\s+", " ", name.lower()).strip()
        entry = {
            "test_name": name,
            "value_raw": val,
            "unit": unit,
            "ref_text": ref,
            "lab_flag": flag,
            "confidence": confidence,
        }
        if dedup_key in seen_idx:
            prev_i = seen_idx[dedup_key]
            rank = {"low": 0, "medium": 1, "high": 2}
            if rank[confidence] > rank[rows[prev_i]["confidence"]]:
                rows[prev_i] = entry
        else:
            seen_idx[dedup_key] = len(rows)
            rows.append(entry)

    for raw_line in raw_text.splitlines():
        line = _clean_tcpdf_fake_bold(re.sub(r"\s{3,}", "  ", raw_line.strip()))
        if len(line) < 2:
            continue
        if _SKIP_LINE_RE.match(line) or _SECTION_HEADING_RE.match(line) or _METHODOLOGY_LINE_RE.match(line):
            pending_name = None
            continue
        # Skip metadata/footer lines (never clear pending_name on Method:/Sample: lines!)
        if re.match(r"^(method|technique|instrument)\s*[:\-]", line, re.I):
            continue
        if re.match(r"^sample\s*[:\-]", line, re.I):
            pending_name = None
            continue
        if _METADATA_LINE_RE.search(line):
            pending_name = None
            continue
        if re.match(
            r"^(age|sex|gender|date|lab\s*name|report\s*date|fasting\s*:|fasting\s+status|"
            r"specimen|interpretation|associate|patient|ref\.\s*by|reg\.?\s*date|location|lacation|note\s*:|user\s*:)\b",
            line,
            re.I,
        ):
            pending_name = None
            continue

        # Multi-line completion: value + unit + ref line paired with preceding test name
        m_val = _VALUE_ONLY_LINE_RE.match(line)
        if m_val and pending_name:
            _add_row(
                pending_name,
                (m_val.group("val") or "").strip(),
                (m_val.group("unit") or "").strip(),
                (m_val.group("ref") or "").strip(),
                _normalize_flag(m_val.group("flag")),
            )
            pending_name = None
            continue

        # Single-line test row (strict)
        m = _LAB_LINE_RE.match(line)
        if m:
            _add_row(
                m.group("name").strip(" :-\t.,"),
                (m.group("val") or "").strip(),
                (m.group("unit") or "").strip(),
                (m.group("ref") or "").strip(),
                _normalize_flag(m.group("flag")),
            )
            pending_name = None
            continue

        # Single-line fallback (preserves readable Name + Value + Unit even if trailing ref text has OCR noise)
        m_loose = _LOOSE_LAB_LINE_RE.match(line)
        if m_loose:
            tail = (m_loose.group("tail") or "").strip()
            extracted_ref = ""
            m_tr = _CLEAN_TAIL_RANGE_RE.search(tail)
            if m_tr:
                extracted_ref = f"{m_tr.group(1)}-{m_tr.group(2)}"
            _add_row(
                m_loose.group("name").strip(" :-\t.,"),
                (m_loose.group("val") or "").strip(),
                (m_loose.group("unit") or "").strip(),
                extracted_ref,
                None,
            )
            pending_name = None
            continue

        # Plain test name candidate (for multi-line layouts like Urea -> Method: ... -> 27.6 mg/dL 16.6 - 48.5)
        if (
            2 <= len(line) <= 45
            and re.match(r"^[A-Za-z][A-Za-z0-9\s,\(\)\-/\.]+$", line)
            and not re.search(r"\d{3,}|[:;]|report|doctor|dr\.|hospital|clinic|result|note|refer", line, re.I)
        ):
            pending_name = line

    return rows
