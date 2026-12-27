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


def preprocess_image_for_ocr(image_path: str) -> Path:
    """Apply lightweight Pillow preprocessing to improve OCR legibility on scans."""
    with Image.open(image_path) as img:
        gray = ImageOps.grayscale(img)
        # Upscale low-resolution screenshots/photos gently
        w, h = gray.size
        if w < 1200:
            scale = min(2.0, 1400.0 / max(w, 1))
            gray = gray.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        contrasted = ImageOps.autocontrast(gray, cutoff=1)
        sharpened = contrasted.filter(ImageFilter.SHARPEN)

        tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        tmp_path = Path(tmp.name)
        tmp.close()
        sharpened.save(str(tmp_path), format="PNG")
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

    preprocessed_path = None
    try:
        preprocessed_path = preprocess_image_for_ocr(image_path)
        result = subprocess.run(
            [tesseract_path, str(preprocessed_path), "stdout", "--psm", "6"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {
            "extraction_method": "ocr_image",
            "extraction_status": "failed",
            "raw_text": "",
            "message": f"Image OCR processing failed: {exc}",
        }
    finally:
        if preprocessed_path is not None:
            preprocessed_path.unlink(missing_ok=True)

    if result.returncode != 0:
        err = (result.stderr or "").strip() or "OCR error"
        return {
            "extraction_method": "ocr_image",
            "extraction_status": "failed",
            "raw_text": "",
            "message": f"OCR could not read this document: {err}",
        }

    text = (result.stdout or "").strip()
    if len(text) < 10:
        return {
            "extraction_method": "ocr_image",
            "extraction_status": "no_text_found",
            "raw_text": text,
            "message": "OCR finished, but very little readable text was detected. The scan quality may be too low.",
        }

    return {
        "extraction_method": "ocr_image",
        "extraction_status": "extracted",
        "raw_text": text,
        "message": "Text extracted from the uploaded image using preprocessed local OCR. Please review any uncertain values.",
    }


def extract_document_text(file_path: str, mime_type: str) -> dict:
    """Automatically extract text from a digital PDF or scanned image report."""
    if mime_type == "application/pdf":
        try:
            reader = PdfReader(str(file_path))
            pages_text = []
            for page in reader.pages:
                pages_text.append(page.extract_text() or "")
            combined = "\n".join(pages_text).strip()
        except Exception as exc:
            return {
                "extraction_method": "pdf_text",
                "extraction_status": "failed",
                "raw_text": "",
                "message": f"Could not read PDF contents: {exc}",
            }

        if len(combined) >= 20:
            return {
                "extraction_method": "pdf_text",
                "extraction_status": "extracted",
                "raw_text": combined,
                "message": f"Text extracted automatically from {len(reader.pages)} PDF page(s).",
            }

        # Likely a scanned image-only PDF
        tesseract_path = get_tesseract_path()
        if not tesseract_path:
            return {
                "extraction_method": "ocr_unavailable",
                "extraction_status": "ocr_unavailable",
                "raw_text": combined,
                "message": (
                    "This PDF contains little or no selectable digital text (it looks like a scanned PDF). "
                    "Automated OCR for scanned PDFs requires local Tesseract OCR to be installed."
                ),
            }
        return {
            "extraction_method": "pdf_text",
            "extraction_status": "no_text_found",
            "raw_text": combined,
            "message": "No selectable text found inside this PDF. Upload a clear digital PDF or PNG/JPG scan.",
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

# Common lab test line patterns:
# 1. "Haemoglobin   10.1   g/dL   12.0 - 15.5   L"
# 2. "Fasting Blood Sugar: 148 mg/dL (70 - 100) High"
# 3. "Total Cholesterol: 238 mg/dL < 200"
# 4. "Vitamin D (25-OH): 18 ng/mL"
_LAB_LINE_RE = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9\s\(\)/\-+\.,]{1,52}?)"
    r"(?:\s{2,}|\t+|\s*[:=]\s*|\s+(?=[+-]?\d))"
    r"(?P<val>(?:[+-]?\d+(?:,\d{3})*(?:\.\d+)?)|(?:[<>]=?\s*\d+(?:\.\d+)?)|(?:\d+\.?[A-Za-z\?]+[^\s]*))"
    r"(?:\s+(?P<unit>(?:[xX×]\s*10[\^4]?\d?\s*/\s*[pµμu]?[lL]|10[\^4]?\d?\s*/\s*[pµμu]?[lL]|mg/dL|g/dL|gm/dL|g%|mmol/L|mEq/L|uIU/mL|µIU/mL|μIU/mL|mIU/L|U/L|IU/L|ng/mL|pg/mL|nmol/L|%|mill/cumm|million/cumm|mill/uL|fl|fL|pg|mm/hr|/cumm|/uL|/µL|/pL|cells/uL|cells/cumm|/mm3|lakhs/uL|mg/L|mcg/dL|ug/dL)))?"
    r"(?:\s*[\(\[]?\s*(?:ref(?:erence)?(?:\s*range)?\s*[:\-]?\s*)?(?P<ref>(?:<=|>=|<|>|≤|≥)?\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:-|–|—|to)\s*\d+(?:,\d{3})*(?:\.\d+)?)?)\s*[\)\]]?)?"
    r"(?:\s+(?P<flag>H|L|HIGH|LOW|CRITICAL|ABN|ABNORMAL))?\s*$",
    re.IGNORECASE,
)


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

    # Age & Sex (common Indian lab format: "Age/Sex: 34 Y / Female" or "Age: 34 Years")
    m_age = re.search(r"\bage\s*(?:/\s*sex)?\s*[:\-]?\s*(\d{1,3})\s*(?:y|yrs?|years?)?", raw_text, re.I)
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
    """Automatically identify test names, values, units, ranges, lab flags & confidence."""
    rows: list[dict] = []
    if not raw_text:
        return rows

    for raw_line in raw_text.splitlines():
        line = re.sub(r"\s{3,}", "  ", raw_line.strip())
        if len(line) < 4:
            continue
        if _SKIP_LINE_RE.match(line):
            continue
        # Skip obvious metadata lines like "Age: 34" or "Date: 21/12/2026"
        if re.match(r"^(age|sex|gender|date|lab\s*name|report\s*date|fasting\s*:|fasting\s+status|sample)\b", line, re.I):
            continue

        m = _LAB_LINE_RE.match(line)
        if not m:
            continue

        name = m.group("name").strip(" :-\t.,")
        val = (m.group("val") or "").strip()
        unit = (m.group("unit") or "").strip()
        ref = (m.group("ref") or "").strip()
        flag = _normalize_flag(m.group("flag"))

        # Guard against falsely matching phone numbers / years as tests
        if len(name) < 2 or name.isdigit():
            continue
        if re.match(r"^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$", val):
            continue

        # Score extraction confidence honestly
        clean_num = bool(re.match(r"^[+-]?\d+(?:,\d{3})*(?:\.\d+)?$", val))
        if clean_num and unit and ref:
            confidence = "high"
        elif clean_num and (unit or ref):
            confidence = "medium"
        else:
            confidence = "low"

        rows.append(
            {
                "test_name": name,
                "value_raw": val,
                "unit": unit,
                "ref_text": ref,
                "lab_flag": flag,
                "confidence": confidence,
            }
        )

    return rows
