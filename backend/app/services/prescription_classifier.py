"""Lightweight Prescription Type Classifier (Digital vs. Handwritten).

Inspired by Step 1 of Ameer et al., Frontiers in Medicine (2026),
DOI: 10.3389/fmed.2026.1856485 (which uses GhostNetV2).

Because training a GhostNetV2 CNN requires a large labelled dataset of real
Indian digital vs. handwritten prescriptions, MediAssist AI uses a practical,
zero-cost, explainable OpenCV heuristic classifier as a lightweight alternative
for local CPU deployment. It NEVER blocks the user — it reports an advisory
detection and reason while letting the user pick their preferred OCR path.
"""

from __future__ import annotations

import numpy as np
from pypdf import PdfReader

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


def classify_prescription_document(file_path: str, mime_type: str) -> dict:
    """Advisory classification returning {'detected_type', 'score', 'reason'}."""
    if mime_type == "application/pdf":
        try:
            reader = PdfReader(str(file_path))
            text = "\n".join((p.extract_text() or "") for p in reader.pages).strip()
            if len(text) >= 25:
                return {
                    "detected_type": "digital",
                    "score": 0.96,
                    "reason": "PDF contains selectable embedded digital text.",
                    "method": "pdf_text_check",
                }
        except Exception:
            pass
        return {
            "detected_type": "scanned_or_handwritten",
            "score": 0.60,
            "reason": "PDF has little or no selectable text (likely scanned or image-based).",
            "method": "pdf_text_check",
        }

    if cv2 is None:
        return {
            "detected_type": "unknown",
            "score": None,
            "reason": "OpenCV is unavailable for visual classification.",
            "method": "unavailable",
        }

    gray = cv2.imread(str(file_path), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        return {
            "detected_type": "unknown",
            "score": None,
            "reason": "Could not inspect image pixels.",
            "method": "unavailable",
        }

    # Resize to consistent inspection width
    h, w = gray.shape[:2]
    if w > 1200:
        gray = cv2.resize(gray, (1200, int(h * (1200 / w))), interpolation=cv2.INTER_AREA)

    # 1. Background smoothness (digital exports have near-zero std dev in white regions)
    bg_std = float(np.std(gray[gray > 200])) if np.any(gray > 200) else 20.0

    # 2. Horizontal projection sharpness (printed text lines align sharply)
    bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    row_sums = np.sum(bw > 0, axis=1).astype(np.float32)
    zero_ratio = float(np.mean(row_sums < (bw.shape[1] * 0.008)))

    # 3. Connected-component height uniformity (printed characters share uniform heights)
    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(bw, connectivity=8)
    heights = [
        stats[i, cv2.CC_STAT_HEIGHT]
        for i in range(1, num_labels)
        if stats[i, cv2.CC_STAT_AREA] >= 18 and stats[i, cv2.CC_STAT_HEIGHT] < bw.shape[0] * 0.25
    ]
    cv_height = float(np.std(heights) / (np.mean(heights) + 1e-5)) if len(heights) >= 12 else 0.9

    # Combine lightweight signals into an explainable advisory score (0=handwritten, 1=digital)
    digital_signals = 0
    reasons = []
    if bg_std < 8.5:
        digital_signals += 1
        reasons.append("uniform clean background")
    if zero_ratio > 0.42:
        digital_signals += 1
        reasons.append("sharp horizontal line gaps")
    if cv_height < 0.62:
        digital_signals += 1
        reasons.append("uniform character heights")

    if digital_signals >= 2:
        return {
            "detected_type": "digital",
            "score": round(0.65 + 0.1 * digital_signals, 2),
            "reason": "Likely digital/printed (" + ", ".join(reasons) + ").",
            "method": "opencv_heuristic_classifier",
        }
    return {
        "detected_type": "handwritten",
        "score": round(0.60 + 0.1 * (3 - digital_signals), 2),
        "reason": "Likely handwritten or photographed scan (irregular stroke/background variation).",
        "method": "opencv_heuristic_classifier",
    }
