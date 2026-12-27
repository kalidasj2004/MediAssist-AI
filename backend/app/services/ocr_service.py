"""Local Tesseract OCR helper (honest status reporting, zero fake output)."""

import shutil
import subprocess
from pathlib import Path


def get_tesseract_path() -> str | None:
    """Return the path to the local Tesseract binary if installed, else None."""
    found = shutil.which("tesseract")
    if found:
        return found

    # Check common Windows installation locations as a convenience
    common_paths = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for candidate in common_paths:
        if candidate.is_file():
            return str(candidate)
    return None


def get_ocr_capabilities() -> dict:
    """Report whether local OCR is available in this environment."""
    tesseract_path = get_tesseract_path()
    if tesseract_path:
        return {
            "available": True,
            "engine": "Tesseract OCR (local)",
            "message": "Local Tesseract OCR is detected and available for basic text extraction demonstrations.",
        }
    return {
        "available": False,
        "engine": None,
        "message": (
            "Prescription images are validated and stored privately in your account "
            "for secure inspection and review. Automated text extraction is currently unavailable."
        ),
    }


def extract_text_local(image_path: str) -> dict:
    """Run local Tesseract OCR if available. Never generates fake or simulated text.

    Returns a dict with keys:
      - ocr_status: 'extracted' | 'no_text_found' | 'ocr_unavailable' | 'ocr_failed'
      - ocr_text: extracted raw text string or None
      - message: human-readable explanation
    """
    tesseract_path = get_tesseract_path()
    if not tesseract_path:
        return {
            "ocr_status": "ocr_unavailable",
            "ocr_text": None,
            "message": (
                "Your prescription image was stored securely and is ready for review. "
                "Automated text extraction is currently unavailable."
            ),
        }

    try:
        result = subprocess.run(
            [tesseract_path, str(image_path), "stdout", "--psm", "6"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        return {
            "ocr_status": "ocr_failed",
            "ocr_text": None,
            "message": f"Local OCR could not process the image: {exc}",
        }

    if result.returncode != 0:
        err = (result.stderr or "").strip() or "Unknown Tesseract error."
        return {
            "ocr_status": "ocr_failed",
            "ocr_text": None,
            "message": f"Local OCR returned an error: {err}",
        }

    extracted = (result.stdout or "").strip()
    if not extracted:
        return {
            "ocr_status": "no_text_found",
            "ocr_text": None,
            "message": (
                "OCR completed, but no readable text was detected. "
                "Handwritten or low-contrast prescriptions often require manual review."
            ),
        }

    return {
        "ocr_status": "extracted",
        "ocr_text": extracted,
        "message": (
            "Raw OCR output extracted (UNVERIFIED). Do not treat this as confirmed "
            "medicine information without verifying against the original prescription "
            "with a doctor or pharmacist."
        ),
    }
