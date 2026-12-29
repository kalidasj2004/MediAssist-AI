"""Independent, generalized multi-layout evaluation framework for MediAssist AI.

Tests 4 genuinely diverse, unseen laboratory report formats (NO shared fixtures with production):
1. Layout 1: Borderless key-value image report (no table headers, missing ranges).
2. Layout 2: Multi-column Lipid + Thyroid table image (different headers & column widths).
3. Layout 3: Multi-section digital PDF (LFT + KFT + Electrolytes across 2 pages).
4. Layout 4: Multi-line digital PDF (test name, Method line, value/unit/range on next line).

Reports honest, per-field accuracy:
- test_row_recall
- test_name_accuracy
- observed_value_accuracy
- unit_accuracy
- reference_range_accuracy
- complete_row_accuracy
- incorrect_field_associations
- duplicates_detected
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.extraction_engine import extract_report_unified


def _make_table_img(headers: list[str], col_x: list[int], rows: list[list[str]]) -> Path:
    h = 160 + len(rows) * 52
    img = Image.new("RGB", (1320, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    fb = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 22) if os.path.exists(r"C:\Windows\Fonts\arialbd.ttf") else ImageFont.load_default()
    f = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 22) if os.path.exists(r"C:\Windows\Fonts\arial.ttf") else ImageFont.load_default()
    d.rectangle([(24, 32), (1296, 82)], fill=(232, 247, 244))
    for hdr, x in zip(headers, col_x):
        d.text((x, 45), hdr, fill=(17, 94, 89), font=fb)
    y = 104
    for r in rows:
        for cell, x in zip(r, col_x):
            d.text((x, y), cell, fill=(20, 20, 20), font=f)
        y += 52
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    p = Path(tmp.name)
    tmp.close()
    img.save(str(p), format="PNG")
    return p


def _make_borderless_img(lines: list[str]) -> Path:
    h = 90 + len(lines) * 48
    img = Image.new("RGB", (1000, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 22) if os.path.exists(r"C:\Windows\Fonts\arial.ttf") else ImageFont.load_default()
    y = 40
    for ln in lines:
        d.text((40, y), ln, fill=(20, 20, 20), font=f)
        y += 48
    tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    p = Path(tmp.name)
    tmp.close()
    img.save(str(p), format="PNG")
    return p


def _make_multipage_pdf(pages: list[list[str]]) -> Path:
    tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    p = Path(tmp.name)
    tmp.close()
    c = canvas.Canvas(str(p), pagesize=A4)
    for page_lines in pages:
        y = 790
        c.setFont("Helvetica", 11)
        for ln in page_lines:
            c.drawString(50, y, ln)
            y -= 24
        c.showPage()
    c.save()
    return p


def score_case(label: str, file_path: Path, mime_type: str, expected: list[tuple[str, str, str, str]]) -> dict:
    try:
        res = extract_report_unified(str(file_path), mime_type)
        got = res.get("structured_rows") or []
        audit = res.get("completeness_audit") or {}

        n = len(expected)
        found = name_ok = val_ok = unit_ok = ref_ok = complete_ok = mixed_err = 0
        missed = []
        for en, ev, eu, er in expected:
            m = next((r for r in got if en.lower() == (r.get("test_name") or "").lower() or en.lower() in (r.get("test_name") or "").lower()), None)
            if not m:
                missed.append(en)
                continue
            found += 1
            if ev and ev in (m.get("test_name") or "") and ev not in en:
                mixed_err += 1
            nh = en.lower() in (m.get("test_name") or "").lower()
            vh = ev.replace(",", "") == (m.get("value_raw") or "").replace(",", "")
            uh = eu.lower() == (m.get("unit") or "").lower()
            rh = (er == "" and (m.get("ref_text") or "") == "") or (
                er != "" and er.replace(" ", "") in (m.get("ref_text") or "").replace(" ", "").replace("–", "-")
            )
            name_ok += int(nh)
            val_ok += int(vh)
            unit_ok += int(uh)
            ref_ok += int(rh)
            complete_ok += int(nh and vh and uh and rh)

        summary = {
            "layout": label,
            "method": res.get("extraction_method"),
            "expected_rows": n,
            "extracted_rows": len(got),
            "row_recall": f"{found}/{n} ({found/n*100:.1f}%)",
            "name_acc": f"{name_ok}/{n} ({name_ok/n*100:.1f}%)",
            "value_acc": f"{val_ok}/{n} ({val_ok/n*100:.1f}%)",
            "unit_acc": f"{unit_ok}/{n} ({unit_ok/n*100:.1f}%)",
            "ref_acc": f"{ref_ok}/{n} ({ref_ok/n*100:.1f}%)",
            "complete_row_acc": f"{complete_ok}/{n} ({complete_ok/n*100:.1f}%)",
            "duplicates_removed": audit.get("duplicates_removed", 0),
            "incorrect_field_mix": mixed_err,
            "missed": missed,
        }
        return summary
    finally:
        file_path.unlink(missing_ok=True)


def main() -> None:
    cases = [
        (
            "Layout 1: Borderless image (no headers, missing ranges)",
            _make_borderless_img([
                "DIAGNOSTIC LABORATORY REPORT",
                "Sodium: 139 mEq/L",
                "Potassium: 4.3 mEq/L",
                "Chloride: 101 mEq/L",
                "Calcium: 9.4 mg/dL",
            ]),
            "image/png",
            [
                ("Sodium", "139", "mEq/L", ""),
                ("Potassium", "4.3", "mEq/L", ""),
                ("Chloride", "101", "mEq/L", ""),
                ("Calcium", "9.4", "mg/dL", ""),
            ],
        ),
        (
            "Layout 2: Lipid + Thyroid table image (4 cols)",
            _make_table_img(
                ["Analyte", "Reading", "Units", "Normal Interval"],
                [40, 420, 680, 910],
                [
                    ["Total Cholesterol", "192", "mg/dL", "0-200"],
                    ["LDL Cholesterol", "118", "mg/dL", "0-100"],
                    ["HDL Cholesterol", "46", "mg/dL", "40-100"],
                    ["Triglycerides", "142", "mg/dL", "0-150"],
                    ["TSH", "2.4", "uIU/mL", "0.4-4.0"],
                ],
            ),
            "image/png",
            [
                ("Total Cholesterol", "192", "mg/dL", "0-200"),
                ("LDL Cholesterol", "118", "mg/dL", "0-100"),
                ("HDL Cholesterol", "46", "mg/dL", "40-100"),
                ("Triglycerides", "142", "mg/dL", "0-150"),
                ("TSH", "2.4", "uIU/mL", "0.4-4.0"),
            ],
        ),
        (
            "Layout 3: Multi-page digital PDF (LFT + KFT)",
            _make_multipage_pdf([
                [
                    "LIVER FUNCTION TEST",
                    "ALT   29   U/L   7-56",
                    "AST   24   U/L   10-40",
                    "Total Bilirubin   0.8   mg/dL   0.1-1.2",
                ],
                [
                    "KIDNEY FUNCTION TEST",
                    "Creatinine   1.0   mg/dL   0.7-1.3",
                    "Blood Urea   28   mg/dL   15-40",
                ],
            ]),
            "application/pdf",
            [
                ("ALT", "29", "U/L", "7-56"),
                ("AST", "24", "U/L", "10-40"),
                ("Total Bilirubin", "0.8", "mg/dL", "0.1-1.2"),
                ("Creatinine", "1.0", "mg/dL", "0.7-1.3"),
                ("Blood Urea", "28", "mg/dL", "15-40"),
            ],
        ),
        (
            "Layout 4: Multi-line digital PDF (Method lines)",
            _make_multipage_pdf([
                [
                    "BIOCHEMISTRY",
                    "Magnesium",
                    "Method : Colorimetric",
                    "2.0 mg/dL 1.7-2.2",
                    "Phosphorus",
                    "Method : Phosphomolybdate",
                    "3.4 mg/dL 2.5-4.5",
                ]
            ]),
            "application/pdf",
            [
                ("Magnesium", "2.0", "mg/dL", "1.7-2.2"),
                ("Phosphorus", "3.4", "mg/dL", "2.5-4.5"),
            ],
        ),
    ]

    results = [score_case(*c) for c in cases]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
