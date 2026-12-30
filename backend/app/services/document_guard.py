"""Generalized document-type guard to keep Medical Reports and Prescriptions strictly separate.

Uses weighted structural indicators (never hardcoded filenames or specific test documents):
- Prescription signals: Rx marker, doctor credentials/registration, dosage forms,
  dosing frequencies (OD/BD/TDS/1-0-1), meal instructions, prescription ID/dispensing text.
- Laboratory report signals: lab panel headings (CBC/LFT/KFT/Lipid/Thyroid),
  reference-range headers, diagnostic analytes, and lab units (g/dL, mg/dL, U/L, cmm, µL).

Never guesses silently: returns 'uncertain' when neither signal strongly dominates.
"""

from __future__ import annotations

import re

_RX_STRONG_RE = [
    re.compile(r"(?:^|\n)\s*rx\s*[:.]?\s*(?:\n|$|\d)", re.IGNORECASE),
    re.compile(r"\bprescription\s+id\b|\bdispensing\s+details\b|\bdo\s+not\s+refill\b", re.IGNORECASE),
    re.compile(r"\bmedication\s+orders?\b|\bmedical\s+prescription\b", re.IGNORECASE),
    re.compile(r"\b\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?\b"),
    re.compile(r"\b(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN)\b"),
    re.compile(r"\b(?:after|before|with)\s+(?:food|meals?|breakfast|lunch|dinner)\b", re.IGNORECASE),
]

_RX_MEDIUM_RE = [
    re.compile(r"\b(?:dr\.?\s+[A-Za-z]|m\.?b\.?b\.?s|m\.?d\.?\s*\(|registration\s+no|reg\.?\s*no)", re.IGNORECASE),
    re.compile(r"\b(?:tablet|tablets|capsule|capsules|inhaler|syrup|ointment|drops|sachet)s?\b", re.IGNORECASE),
    re.compile(r"\b(?:once|twice|thrice)\s+(?:a\s+)?(?:daily|nightly)\b|\bfor\s+\d+\s+(?:days?|weeks?|months?)\b", re.IGNORECASE),
    re.compile(r"\bregular\s+use\b|\bcontinuous\s+use\b|\buntil\s+next\s+review\b", re.IGNORECASE),
    re.compile(r"\b(?:mg|mcg)\b", re.IGNORECASE),
]

_LAB_STRONG_RE = [
    re.compile(r"\b(?:reference\s+range|biological\s+ref|normal\s+range|observed\s+value|ref\.?\s*interval)\b", re.IGNORECASE),
    re.compile(r"\b(?:complete\s+blood\s+count|cbc\b|haematology|hematology|biochemistry|pathology|renal\s+function|liver\s+function|lipid\s+profile|thyroid\s+function|urine\s+analysis)\b", re.IGNORECASE),
    re.compile(r"\b(?:haemoglobin|hemoglobin|erythrocyte|leucocyte|leukocyte|platelet\s+count|hematocrit|neutrophils|lymphocytes|eosinophils|monocytes|basophils|mcv|mch|mchc|rdw)\b", re.IGNORECASE),
    re.compile(r"\b(?:bilirubin|sgot|sgpt|alkaline\s+phosphatase|creatinine|uric\s+acid|triglycerides|cholesterol|hba1c|tsh\b)\b", re.IGNORECASE),
]

_LAB_MEDIUM_RE = [
    re.compile(r"\b(?:specimen|sample\s+type|lab\s*no|method\s*:|report\s+released|collected\s+on)\b", re.IGNORECASE),
    re.compile(r"\b(?:g/dl|mg/dl|u/l|iu/l|meq/l|mmol/l|fl|pg|/cmm|million/cmm|uiu/ml|ng/ml)\b", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?\b"),
]


def detect_document_kind(raw_text: str) -> dict:
    """Classify extracted text into 'prescription', 'lab_report', or 'uncertain'."""
    text = (raw_text or "").strip()
    if len(text) < 20:
        return {
            "kind": "uncertain",
            "confidence": "low",
            "rx_score": 0,
            "lab_score": 0,
            "reason": "Too little readable text to determine document type safely.",
        }

    rx_hits = [len(p.findall(text)) for p in _RX_STRONG_RE]
    rx_med = [len(p.findall(text)) for p in _RX_MEDIUM_RE]
    rx_score = sum(min(h, 2) * 3 for h in rx_hits) + sum(min(h, 2) * 1 for h in rx_med)

    lab_hits = [len(p.findall(text)) for p in _LAB_STRONG_RE]
    lab_med = [len(p.findall(text)) for p in _LAB_MEDIUM_RE]
    lab_score = sum(min(h, 2) * 3 for h in lab_hits) + sum(min(h, 2) * 1 for h in lab_med)

    if rx_score >= 6 and rx_score >= lab_score + 4:
        return {
            "kind": "prescription",
            "confidence": "high" if rx_score >= 10 else "medium",
            "rx_score": rx_score,
            "lab_score": lab_score,
            "reason": "Contains strong medical prescription indicators (e.g., Rx/dosage forms/frequency/meal instructions) rather than laboratory reference-range tables.",
        }

    if lab_score >= 6 and lab_score >= rx_score + 4:
        return {
            "kind": "lab_report",
            "confidence": "high" if lab_score >= 10 else "medium",
            "rx_score": rx_score,
            "lab_score": lab_score,
            "reason": "Contains strong laboratory report indicators (diagnostic analytes, units, and/or reference ranges).",
        }

    return {
        "kind": "uncertain",
        "confidence": "low",
        "rx_score": rx_score,
        "lab_score": lab_score,
        "reason": "Document type could not be determined confidently from extracted text.",
    }
