"""Generalized, layout-independent Medical Report Extraction Engine.

Architecture:
1. Multi-strategy extraction:
   - Digital PDFs -> multi-page `pypdf` embedded text extraction.
   - Images -> OpenCV shadow-normalized + contrast preprocessing, dual-PSM (6 & 4)
     coordinate-based Tesseract TSV table extraction, and 3x LSTM numeric cell re-OCR.
2. Reconciliation:
   - Primary trust goes to coordinate-based TSV rows (zero column mixing).
   - Recovers valid rows missed by table boundaries (e.g., secondary/continuation tables)
     using the layout-agnostic text parser, with strict deduplication.
3. Completeness Auditing (NO hardcoded row counts or test lists):
   - Independently counts candidate result lines across the entire document.
   - Surfaces any unparsed candidate lines so potential valid tests are never silently dropped.
   - Tracks separate field-level confidence (test_name, observed_value, unit, reference_range).
"""

from __future__ import annotations

import re

from app.services.report_extractor import (
    _METADATA_LINE_RE,
    _METHODOLOGY_LINE_RE,
    _SECTION_HEADING_RE,
    _SKIP_LINE_RE,
    extract_document_text,
    extract_lab_rows_from_text,
)


def _norm_key(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\(\)%]", " ", (name or "").lower())).strip()


def _row_richness(row: dict) -> tuple[int, int, int, int]:
    """Score completeness of an extracted row (prefer rows with value, unit, and range)."""
    return (
        1 if (row.get("value_raw") or "").strip() else 0,
        1 if (row.get("unit") or "").strip() else 0,
        1 if (row.get("ref_text") or "").strip() else 0,
        {"low": 0, "medium": 1, "high": 2}.get(row.get("confidence", "low"), 0),
    )


def reconcile_extractions(
    table_rows: list[dict] | None,
    text_rows: list[dict] | None,
) -> tuple[list[dict], int]:
    """Merge coordinate-based table rows with text-parsed rows without losing or duplicating tests."""
    merged: list[dict] = []
    index_by_key: dict[str, int] = {}
    duplicates_removed = 0

    # Primary pass: coordinate-based table rows (highest column-isolation trust)
    for row in (table_rows or []):
        key = _norm_key(row.get("test_name", ""))
        if not key:
            continue
        item = {**row, "recovery_source": row.get("recovery_source") or "tsv_table"}
        if key in index_by_key:
            duplicates_removed += 1
            prev_i = index_by_key[key]
            if _row_richness(item) > _row_richness(merged[prev_i]):
                merged[prev_i] = item
        else:
            index_by_key[key] = len(merged)
            merged.append(item)

    # Secondary pass: recover valid rows caught by the text parser but missed by table bounds
    for row in (text_rows or []):
        key = _norm_key(row.get("test_name", ""))
        if not key:
            continue
        item = {**row, "recovery_source": "text_fallback"}
        if key in index_by_key:
            duplicates_removed += 1
            prev_i = index_by_key[key]
            prev = merged[prev_i]
            # Enrich missing unit or ref_text ONLY when empty on primary row
            if not (prev.get("unit") or "").strip() and (item.get("unit") or "").strip():
                prev["unit"] = item["unit"]
            if not (prev.get("ref_text") or "").strip() and (item.get("ref_text") or "").strip():
                prev["ref_text"] = item["ref_text"]
        else:
            index_by_key[key] = len(merged)
            merged.append(item)

    return merged, duplicates_removed


def _is_candidate_result_line(line: str) -> bool:
    """Layout-independent check for a line that looks like a potential lab test + numeric value."""
    s = line.strip()
    if len(s) < 4:
        return False
    if _SKIP_LINE_RE.match(s) or _SECTION_HEADING_RE.match(s) or _METHODOLOGY_LINE_RE.match(s):
        return False
    if _METADATA_LINE_RE.search(s):
        return False
    if re.match(
        r"^(?:age|sex|gender|date|lab\s*name|report\s*date|fasting\s*:|sample|specimen|"
        r"patient|name\s*:|referred|ref\.?\s*by|reg\.?|client|user\s*:|note\s*:|"
        r"interpretation|page\s+\d+|printed|address|phone|tel|email|method|technique)",
        s,
        re.IGNORECASE,
    ):
        return False
    # Must contain both alphabetic text (potential test name) AND at least one number
    has_alpha = len(re.findall(r"[A-Za-z]", s)) >= 2
    has_num = bool(re.search(r"\b\d+(?:[.,]\d+)?\b", s))
    if not (has_alpha and has_num):
        return False
    # Exclude pure dates or long phone/ID numbers without units
    if re.match(r"^\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}$", s):
        return False
    return True


def _build_field_confidence_summary(rows: list[dict]) -> dict:
    total = len(rows)
    return {
        "total": total,
        "test_name_present": sum(1 for r in rows if (r.get("test_name") or "").strip()),
        "observed_value_present": sum(1 for r in rows if (r.get("value_raw") or "").strip()),
        "unit_present": sum(1 for r in rows if (r.get("unit") or "").strip()),
        "reference_range_present": sum(
            1
            for r in rows
            if (r.get("ref_text") or "").strip().lower() not in ("", "not supplied", "not available", "reference range unavailable")
        ),
    }


def audit_extraction_completeness(
    raw_text: str,
    extracted_rows: list[dict],
    unparsed_rows: list[str] | None = None,
    duplicates_removed: int = 0,
) -> dict:
    """Dynamically compare candidate result lines in the document against extracted rows."""
    extracted_keys = [_norm_key(r.get("test_name", "")) for r in extracted_rows if r.get("test_name")]
    extracted_vals = {re.sub(r"[,\s]", "", (r.get("value_raw") or "")) for r in extracted_rows if r.get("value_raw")}

    candidates: list[str] = []
    unparsed_candidates: list[str] = list(unparsed_rows or [])

    for raw_line in (raw_text or "").splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not _is_candidate_result_line(line):
            continue
        candidates.append(line)
        line_norm = _norm_key(line)
        matched = any(k and k in line_norm for k in extracted_keys)
        if not matched:
            nums = [re.sub(r"[,\s]", "", n) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", line)]
            if not any(n in extracted_vals for n in nums):
                if line not in unparsed_candidates:
                    unparsed_candidates.append(line)

    cand_count = max(len(candidates), len(extracted_rows))
    coverage = round(len(extracted_rows) / cand_count, 3) if cand_count > 0 else None

    return {
        "candidate_rows_detected": len(candidates),
        "extracted_rows_count": len(extracted_rows),
        "duplicates_removed": duplicates_removed,
        "unparsed_candidates": unparsed_candidates[:20],
        "coverage_ratio": coverage,
        "field_completeness": _build_field_confidence_summary(extracted_rows),
    }


def extract_report_unified(file_path: str, mime_type: str) -> dict:
    """Single reusable entry point for digital PDFs, scanned PDFs, and laboratory report images."""
    extraction = extract_document_text(file_path, mime_type)
    raw_text = extraction.get("raw_text") or ""
    table_rows = extraction.get("structured_rows")
    text_rows = extract_lab_rows_from_text(raw_text)

    if table_rows:
        rows, dups = reconcile_extractions(table_rows, text_rows)
        method = extraction.get("extraction_method") or "ocr_image_table"
    else:
        rows, dups = reconcile_extractions(None, text_rows)
        method = extraction.get("extraction_method") or "text_parse"

    audit = audit_extraction_completeness(
        raw_text=raw_text,
        extracted_rows=rows,
        unparsed_rows=extraction.get("unparsed_rows"),
        duplicates_removed=dups,
    )

    return {
        **extraction,
        "extraction_method": method,
        "structured_rows": rows,
        "completeness_audit": audit,
    }
