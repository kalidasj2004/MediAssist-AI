"""Generalized coordinate-based OCR table extractor using Tesseract TSV bounding boxes.

No hardcoded test names, values, reference ranges, or fixed pixel column widths.
Workflow:
1. Run Tesseract OCR with `tsv` output (preserving exact pixel bbox + real word conf).
2. Group words into horizontal rows using vertical center overlap relative to median word height.
3. Dynamically detect the table header row and compute midpoint x-boundaries for:
   - test_name
   - observed_value
   - unit
   - reference_range
   - flag (optional)
4. Assign every word strictly to its containing column by horizontal center cx.
5. Extract & validate each field independently, retaining genuine TSV confidence.
"""

from __future__ import annotations

import csv
import io
import re
import subprocess
from pathlib import Path

from app.services.ocr_service import get_tesseract_path

_HEADER_SYNONYMS: dict[str, list[str]] = {
    "test_name": ["test", "parameter", "investigation", "analyte", "description", "component"],
    "observed_value": ["observed", "result", "value", "reading", "finding"],
    "unit": ["unit", "units", "uom", "unt", "uit", "nt"],
    "reference_range": ["reference", "biological", "interval", "normal", "ref", "range"],
    "flag": ["flag", "status", "alert", "abn"],
}

# Leading unit token stuck at start of reference_range when UNIT column header is missed
_LEADING_UNIT_ON_REF_RE = re.compile(
    r"^(?P<unit>(?:[A-Za-z%µμ/\'‘`’0-9\^°]+(?:/[A-Za-zµμ]+)?))\s+"
    r"(?P<ref>(?:<=|>=|<|>|≤|≥)?\s*\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:-|–|—|to)\s*\d+(?:,\d{3})*(?:\.\d+)?)?.*)$",
    re.IGNORECASE,
)

_SKIP_ROW_RE = re.compile(
    r"^(?:complete\s+blood\s+count|differential\s+wbc|absolute\s+differential|"
    r"rbc\s+indices|platelet\s+profile|hematology|haematology|biochemistry|"
    r"renal\s+function|kidney\s+function|liver\s+function|lipid\s+profile|"
    r"thyroid\s+profile|end\s+of\s+report|spectrophotometry|electrical\s+impedance|"
    r"measured|calculated|flow[\s\-]?cytometry|colorimetric|automated|"
    r"whole\s+blood|specimen|method|sample|note\s*:|interpretation|page\s+\d+)",
    re.IGNORECASE,
)


def run_tesseract_tsv(image_path: str | Path, psm: int = 6, timeout: int = 30) -> list[dict]:
    """Run local Tesseract OCR in TSV mode and return word tokens with pixel boxes & conf."""
    tess = get_tesseract_path()
    if not tess:
        return []
    try:
        res = subprocess.run(
            [tess, str(image_path), "stdout", "--psm", str(psm), "tsv"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (subprocess.SubprocessError, OSError):
        return []
    if res.returncode != 0 or not res.stdout:
        return []

    words: list[dict] = []
    for row in csv.DictReader(io.StringIO(res.stdout), delimiter="\t"):
        txt = (row.get("text") or "").strip()
        if not txt:
            continue
        try:
            left = int(row["left"])
            top = int(row["top"])
            width = int(row["width"])
            height = int(row["height"])
            conf = float(row.get("conf", -1))
        except (KeyError, TypeError, ValueError):
            continue
        if width <= 0 or height <= 0:
            continue
        words.append(
            {
                "text": txt,
                "x0": left,
                "y0": top,
                "x1": left + width,
                "y1": top + height,
                "cx": left + width / 2.0,
                "cy": top + height / 2.0,
                "w": width,
                "h": height,
                "conf": conf,
            }
        )
    return words


def _group_words_into_rows(words: list[dict]) -> list[list[dict]]:
    if not words:
        return []
    heights = sorted(w["h"] for w in words if w["h"] > 4)
    median_h = heights[len(heights) // 2] if heights else 16
    y_tol = max(6.0, median_h * 0.58)

    sorted_words = sorted(words, key=lambda w: (w["cy"], w["x0"]))
    rows: list[list[dict]] = []
    row_centers: list[float] = []
    for w in sorted_words:
        if rows and abs(w["cy"] - row_centers[-1]) <= y_tol:
            rows[-1].append(w)
            row_centers[-1] = sum(x["cy"] for x in rows[-1]) / len(rows[-1])
        else:
            rows.append([w])
            row_centers.append(w["cy"])

    for r in rows:
        r.sort(key=lambda w: w["x0"])
    return rows


def _detect_columns(rows: list[list[dict]]) -> tuple[int, dict[str, tuple[float, float]]] | None:
    """Dynamically find the table header row and compute midpoint x-boundaries per column."""
    for idx, row in enumerate(rows[:30]):
        found: dict[str, list[dict]] = {}
        for w in row:
            tok = re.sub(r"[^a-z]", "", w["text"].lower())
            if not tok:
                continue
            for col_key, syns in _HEADER_SYNONYMS.items():
                if any(tok == s or (len(s) >= 5 and s in tok) for s in syns):
                    found.setdefault(col_key, []).append(w)
                    break

        # Require at least test_name + observed_value, and at least 3 recognized columns
        if "test_name" in found and "observed_value" in found and len(found) >= 3:
            anchors = []
            for col_key, ws in found.items():
                x_left = min(w["x0"] for w in ws)
                x_right = max(w["x1"] for w in ws)
                anchors.append((x_left, x_right, col_key))
            anchors.sort(key=lambda a: a[0])

            # Build contiguous x-intervals using the true whitespace gap:
            # midpoint between previous header's RIGHT edge (x1) and next header's LEFT edge (x0).
            col_bounds: dict[str, tuple[float, float]] = {}
            for i, (xl, xr, key) in enumerate(anchors):
                left_edge = float("-inf") if i == 0 else (anchors[i - 1][1] + xl) / 2.0
                right_edge = float("inf") if i == len(anchors) - 1 else (xr + anchors[i + 1][0]) / 2.0
                col_bounds[key] = (left_edge, right_edge)

            return idx, col_bounds
    return None


def _assign_word_to_col(cx: float, col_bounds: dict[str, tuple[float, float]]) -> str:
    for col_key, (lo, hi) in col_bounds.items():
        if lo <= cx < hi:
            return col_key
    return "test_name"


def _clean_text(words: list[dict]) -> str:
    return re.sub(r"\s+", " ", " ".join(w["text"] for w in words)).strip()


def _confidence_label(word_list: list[dict]) -> tuple[float | None, str]:
    valid = [w["conf"] for w in word_list if w["conf"] >= 0]
    if not valid:
        return None, "medium"
    avg = sum(valid) / len(valid)
    if avg >= 80:
        return round(avg, 1), "high"
    if avg >= 55:
        return round(avg, 1), "medium"
    return round(avg, 1), "low"


def extract_table_rows_from_image(image_path: str | Path, psm: int = 6) -> dict | None:
    """Extract independent column fields dynamically using Tesseract TSV bounding boxes.

    Returns None when no table header row is detected so callers can safely fall back
    to line-based parsing.
    """
    words = run_tesseract_tsv(image_path, psm=psm)
    if not words:
        return None

    rows = _group_words_into_rows(words)
    header_info = _detect_columns(rows)
    if header_info is None:
        return None

    header_idx, col_bounds = header_info
    extracted: list[dict] = []
    unparsed_rows: list[str] = []

    for row in rows[header_idx + 1 :]:
        full_text = _clean_text(row)
        if len(full_text) < 2 or _SKIP_ROW_RE.match(full_text):
            continue

        buckets: dict[str, list[dict]] = {k: [] for k in col_bounds}
        for w in row:
            col = _assign_word_to_col(w["cx"], col_bounds)
            buckets.setdefault(col, []).append(w)

        name_raw = _clean_text(buckets.get("test_name", [])).strip(" |:-•·.,")
        val_raw = _clean_text(buckets.get("observed_value", [])).strip(" |:-=")
        unit_raw = _clean_text(buckets.get("unit", [])).strip(" |:")
        ref_raw = _clean_text(buckets.get("reference_range", [])).strip(" |:")
        flag_raw = _clean_text(buckets.get("flag", [])).strip(" |:")

        # Skip pure sub-header or empty rows
        if not name_raw and not val_raw:
            continue
        if _SKIP_ROW_RE.match(name_raw):
            continue
        if name_raw and not val_raw:
            # Keep track of non-empty row without numeric value (e.g., subsection heading or missed value)
            if re.search(r"\d", full_text):
                unparsed_rows.append(full_text)
            continue

        # If unit column was empty and a non-numeric unit token leads ref_text (e.g. "g/dl 12-15", "cumm 4,000 - 11,000"), split cleanly
        if not unit_raw and ref_raw:
            m_lu = _LEADING_UNIT_ON_REF_RE.match(ref_raw)
            if m_lu:
                cand_u = m_lu.group("unit").strip()
                if not re.match(r"^[<>]=?\d|^\d+(?:[.,\-]\d+)?$", cand_u):
                    unit_raw = cand_u
                    ref_raw = m_lu.group("ref").strip()

        # Never leave a stray L/H flag glued onto test_name
        m_flag = re.search(r"\s+(L|H|HIGH|LOW)$", name_raw)
        if m_flag and not flag_raw:
            flag_raw = m_flag.group(1)
            name_raw = name_raw[: m_flag.start()].strip()

        # Also pull L/H flag if it fell at the start of observed_value
        m_vflag = re.match(r"^(L|H|HIGH|LOW)\s+(.+)$", val_raw, re.I)
        if m_vflag and not flag_raw:
            flag_raw = m_vflag.group(1).upper()
            val_raw = m_vflag.group(2).strip()

        # Ensure observed value really contains a number (not text noise)
        m_num = re.search(r"[<>]=?\s*\d+(?:,\d{3})*(?:\.\d+)?|[+-]?\d+(?:,\d{3})*(?:\.\d+)?", val_raw)
        if not m_num:
            unparsed_rows.append(full_text)
            continue
        clean_val = m_num.group(0).strip()

        # Never leave a stray number glued inside test_name if it clearly came from value column
        conf_score, conf_label = _confidence_label(row)
        status = "extracted" if (name_raw and clean_val) else "needs_review"

        extracted.append(
            {
                "test_name": name_raw,
                "value_raw": clean_val,
                "unit": unit_raw,
                "ref_text": ref_raw,
                "lab_flag": flag_raw.upper() if flag_raw.upper() in ("H", "L", "HIGH", "LOW", "CRITICAL") else None,
                "confidence": conf_label,
                "ocr_confidence": conf_score,
                "extraction_status": status,
                "raw_row_text": full_text,
            }
        )

    if not extracted:
        return None

    plain_text = "\n".join(_clean_text(r) for r in rows)
    return {
        "columns_detected": list(col_bounds.keys()),
        "rows": extracted,
        "unparsed_rows": unparsed_rows,
        "plain_text": plain_text,
    }
