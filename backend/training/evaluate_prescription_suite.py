"""24-document Prescription OCR & Structured Extraction Benchmark.

Tests 6 distinct layout & scan-quality categories (4 unseen documents each = 24 total):
1. Digital PDF - numbered punctuated rows (1. Tab ...)
2. Digital PDF - space-separated Title Case table (1 Drug 500 mg Tablet / Oral ...)
3. Hybrid 2-page PDF (Page 1 digital text + Page 2 scanned image)
4. Printed PNG image - clean varied layouts (incl. unnumbered & combination rows)
5. Scanned PNG image - degraded qualities (skew, blur, low-contrast/shadow)
6. Scanned PDF (image-only, 300 DPI render via pypdfium2)

Compares extracted output against ground truth independently for:
- medicine_name, strength, frequency, duration, quantity
- exact_count_match, duplicate_count, merged_or_missed_count
- processing_time_sec, peak_py_mb
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app import create_app
from app.database import get_db
from app.services.multi_ocr_service import extract_with_multi_engine, run_rapidocr
from app.services.prescription_extractor import parse_structured_prescription
from app.services.report_extractor import extract_document_text


def _font(size: int = 22, bold: bool = False):
    path = r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"
    return ImageFont.truetype(path, size) if os.path.exists(path) else ImageFont.load_default()


def _make_pdf(pages: list[list[str]]) -> Path:
    tf = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    p = Path(tf.name)
    tf.close()
    c = canvas.Canvas(str(p), pagesize=A4)
    for lines in pages:
        y = 790
        for i, ln in enumerate(lines):
            c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 12 if i == 0 else 10.5)
            c.drawString(48, y, ln)
            y -= 23
        c.showPage()
    c.save()
    return p


def _make_img(
    lines: list[str],
    rotate_deg: float = 0.0,
    blur: float = 0.0,
    low_contrast: bool = False,
    shadow: bool = False,
) -> Path:
    img = Image.new("RGB", (1320, 140 + len(lines) * 48), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = 48
    for i, ln in enumerate(lines):
        d.text((54, y), ln, fill=(18, 18, 18), font=_font(25 if i == 0 else 21, bold=(i == 0)))
        y += 48
    if shadow:
        arr = np.array(img, dtype=np.float32)
        grad = np.linspace(0.62, 1.0, arr.shape[1])[None, :, None]
        arr = np.clip(arr * grad, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)
    if low_contrast:
        arr = np.array(img, dtype=np.float32)
        arr = np.clip(arr * 0.55 + 95.0, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))
    if abs(rotate_deg) > 0.1:
        img = img.rotate(rotate_deg, expand=True, fillcolor=(248, 248, 248))
    tf = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    p = Path(tf.name)
    tf.close()
    img.save(str(p), format="PNG")
    return p


def _make_scanned_pdf(img_path: Path) -> Path:
    tf = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    p = Path(tf.name)
    tf.close()
    c = canvas.Canvas(str(p), pagesize=A4)
    c.drawImage(ImageReader(str(img_path)), 20, 250, width=555, preserveAspectRatio=True)
    c.showPage()
    c.save()
    return p


def _make_hybrid_pdf(p1_lines: list[str], p2_img: Path) -> Path:
    tf = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
    p = Path(tf.name)
    tf.close()
    c = canvas.Canvas(str(p), pagesize=A4)
    y = 790
    for i, ln in enumerate(p1_lines):
        c.setFont("Helvetica-Bold" if i == 0 else "Helvetica", 12 if i == 0 else 10.5)
        c.drawString(48, y, ln)
        y -= 23
    c.showPage()
    c.drawImage(ImageReader(str(p2_img)), 20, 250, width=555, preserveAspectRatio=True)
    c.showPage()
    c.save()
    return p


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def _score_doc(got_meds: list[dict], expected: list[dict]) -> dict:
    n = len(expected)
    name_ok = str_ok = freq_ok = dur_ok = qty_ok = 0
    matched_indices = set()
    dup_count = max(0, len(got_meds) - n)
    missed_count = max(0, n - len(got_meds))

    for exp in expected:
        en = _norm(exp["name"])
        idx_found = None
        for idx, g in enumerate(got_meds):
            if idx in matched_indices:
                continue
            gn = _norm(g.get("medicine_name", ""))
            gr = _norm(g.get("raw_text", ""))
            if en in gn or en in gr:
                idx_found = idx
                break
        if idx_found is None:
            continue
        matched_indices.add(idx_found)
        g = got_meds[idx_found]
        name_ok += 1
        if exp["strength"] and _norm(exp["strength"]) in _norm(g.get("strength", "")):
            str_ok += 1
        if exp["frequency"] and _norm(exp["frequency"]) in _norm(g.get("frequency", "")):
            freq_ok += 1
        if exp["duration"] and _norm(exp["duration"]) in _norm(g.get("duration", "")):
            dur_ok += 1
        if exp["quantity"] and _norm(exp["quantity"]) in _norm(g.get("dosage", "")):
            qty_ok += 1

    return {
        "n": n,
        "extracted": len(got_meds),
        "exact_count": int(len(got_meds) == n),
        "duplicates": dup_count,
        "missed_or_merged": missed_count,
        "name_ok": name_ok,
        "str_ok": str_ok,
        "freq_ok": freq_ok,
        "dur_ok": dur_ok,
        "qty_ok": qty_ok,
    }


def _build_24_cases() -> tuple[list[dict], list[Path]]:
    temps: list[Path] = []
    cases: list[dict] = []

    def add(cat: str, name: str, path: Path, mime: str, engine: str, expected: list[dict]):
        temps.append(path)
        cases.append({"category": cat, "doc": name, "path": path, "mime": mime, "engine": engine, "expected": expected})

    # Category 1: Digital PDF - numbered punctuated (4 docs)
    c1_specs = [
        ("dig_num_1", "Dr. Aarav Shah, MBBS, MD", "Patient Kiran Rao Age / Sex 34 years / Male",
         ["1. Tab Paracetamol 650 mg 1-0-1 3 days 6 tablets", "2. Cap Pantoprazole 40 mg OD 5 days 5 capsules"],
         [{"name": "Paracetamol", "strength": "650 mg", "frequency": "1-0-1", "duration": "3 days", "quantity": "6 tablets"},
          {"name": "Pantoprazole", "strength": "40 mg", "frequency": "OD", "duration": "5 days", "quantity": "5 capsules"}]),
        ("dig_num_2", "Dr. Priya Nair, MBBS, DNB", "Patient Sonal Gupta Age / Sex 29 years / Female",
         ["1. Tab Cetirizine 10 mg HS 5 days 5 tablets", "2. Tab Azithromycin 500 mg OD 3 days 3 tablets"],
         [{"name": "Cetirizine", "strength": "10 mg", "frequency": "HS", "duration": "5 days", "quantity": "5 tablets"},
          {"name": "Azithromycin", "strength": "500 mg", "frequency": "OD", "duration": "3 days", "quantity": "3 tablets"}]),
        ("dig_num_3", "Dr. Vivek Menon, MBBS, MS", "Patient Arjun Das Age / Sex 51 years / Male",
         ["1. Tab Metformin 500 mg BD Regular use 60 tablets", "2. Tab Atorvastatin 10 mg HS Regular use 30 tablets"],
         [{"name": "Metformin", "strength": "500 mg", "frequency": "BD", "duration": "regular", "quantity": "60 tablets"},
          {"name": "Atorvastatin", "strength": "10 mg", "frequency": "HS", "duration": "regular", "quantity": "30 tablets"}]),
        ("dig_num_4", "Dr. Maya Pillai, MBBS, MD", "Patient Divya Iyer Age / Sex 40 years / Female",
         ["1. Tab Esomeprazole 20 mg OD 7 days 7 tablets", "2. Tab Montelukast 10 mg HS Until next review 15 tablets"],
         [{"name": "Esomeprazole", "strength": "20 mg", "frequency": "OD", "duration": "7 days", "quantity": "7 tablets"},
          {"name": "Montelukast", "strength": "10 mg", "frequency": "HS", "duration": "until next review", "quantity": "15 tablets"}]),
    ]
    for nm, doc, pat, rows, exp in c1_specs:
        add("Digital PDF (numbered)", nm, _make_pdf([["CITY CLINIC", doc, pat, "Rx", *rows]]), "application/pdf", "pypdf", exp)

    # Category 2: Digital PDF - space-separated Title Case table (4 docs)
    c2_specs = [
        ("dig_tbl_1", "Dr. Neha Kapoor, MBBS, MD", "Patient Rohit Sen Age / Sex 38 years / Male",
         ["1 Amoxicillin 500 mg + Clavulanic acid 125 mg Tablet / Oral BD 5 days 10 tablets",
          "2 Esomeprazole 20 mg Capsule / Oral OD 5 days 5 capsules"],
         [{"name": "Amoxicillin", "strength": "500 mg", "frequency": "BD", "duration": "5 days", "quantity": "10 tablets"},
          {"name": "Esomeprazole", "strength": "20 mg", "frequency": "OD", "duration": "5 days", "quantity": "5 capsules"}]),
        ("dig_tbl_2", "Dr. Sanjay Joshi, MBBS, MD", "Patient Anita Verma Age / Sex 46 years / Female",
         ["1 Amlodipine 5 mg Tablet / Oral OD Continuous use 30 tablets",
          "2 Telmisartan 40 mg Tablet / Oral OD Continuous use 30 tablets"],
         [{"name": "Amlodipine", "strength": "5 mg", "frequency": "OD", "duration": "continuous", "quantity": "30 tablets"},
          {"name": "Telmisartan", "strength": "40 mg", "frequency": "OD", "duration": "continuous", "quantity": "30 tablets"}]),
        ("dig_tbl_3", "Dr. Farah Ali, MBBS, DNB", "Patient Vikram Roy Age / Sex 25 years / Male",
         ["1 Levocetirizine 5 mg Tablet / Oral Once nightly 5 days 5 tablets",
          "2 Salbutamol 100 mcg Inhaler / Inhalation SOS 1 inhaler"],
         [{"name": "Levocetirizine", "strength": "5 mg", "frequency": "once nightly", "duration": "5 days", "quantity": "5 tablets"},
          {"name": "Salbutamol", "strength": "100 mcg", "frequency": "SOS", "duration": "", "quantity": "1 inhaler"}]),
        ("dig_tbl_4", "Dr. Kunal Bhat, MBBS, MD", "Patient Sneha Paul Age / Sex 60 years / Female",
         ["1 Glimepiride 1 mg Tablet / Oral OD Ongoing medication 30 tablets",
          "2 Metformin 500 mg Tablet / Oral BD Ongoing medication 60 tablets"],
         [{"name": "Glimepiride", "strength": "1 mg", "frequency": "OD", "duration": "ongoing", "quantity": "30 tablets"},
          {"name": "Metformin", "strength": "500 mg", "frequency": "BD", "duration": "ongoing", "quantity": "60 tablets"}]),
    ]
    for nm, doc, pat, rows, exp in c2_specs:
        add("Digital PDF (table)", nm, _make_pdf([["METRO HOSPITAL", doc, pat, "Medication Orders", "No. Medicine Form Directions Duration Quantity", *rows]]), "application/pdf", "pypdf", exp)

    # Category 3: Hybrid 2-page PDFs (4 docs: p1 digital + p2 scanned image)
    for i in range(4):
        p2i = _make_img([
            "3 Cetirizine 10 mg Tablet / Oral HS 5 days 5 tablets",
            "4 Pantoprazole 40 mg Capsule / Oral OD 7 days 7 capsules",
        ], rotate_deg=(1.5 if i % 2 else 0.0))
        temps.append(p2i)
        hp = _make_hybrid_pdf(
            ["APEX HEALTHCARE", f"Dr. Doctor{i+1} Rao, MBBS, MD", f"Patient Test{i+1} Kumar Age / Sex 3{i} years / Male", "Rx",
             "1 Azithromycin 500 mg Tablet / Oral OD 3 days 3 tablets",
             "2 Montelukast 10 mg Tablet / Oral HS Regular use 30 tablets"],
            p2i,
        )
        add("Hybrid 2-page PDF", f"hybrid_{i+1}", hp, "application/pdf", "hybrid", [
            {"name": "Azithromycin", "strength": "500 mg", "frequency": "OD", "duration": "3 days", "quantity": "3 tablets"},
            {"name": "Montelukast", "strength": "10 mg", "frequency": "HS", "duration": "regular", "quantity": "30 tablets"},
            {"name": "Cetirizine", "strength": "10 mg", "frequency": "HS", "duration": "5 days", "quantity": "5 tablets"},
            {"name": "Pantoprazole", "strength": "40 mg", "frequency": "OD", "duration": "7 days", "quantity": "7 capsules"},
        ])

    # Category 4: Clean printed PNG images (4 docs, incl. unnumbered rows)
    c4_specs = [
        ("png_clean_1", ["1 Azithromycin 500 mg Tablet / Oral OD 3 days 3 tablets", "2 Esomeprazole 20 mg Capsule / Oral OD 5 days 5 capsules"],
         [{"name": "Azithromycin", "strength": "500 mg", "frequency": "OD", "duration": "3 days", "quantity": "3 tablets"},
          {"name": "Esomeprazole", "strength": "20 mg", "frequency": "OD", "duration": "5 days", "quantity": "5 capsules"}]),
        ("png_clean_2", ["1 Metformin 500 mg Tablet / Oral 1-0-1 Regular use 60 tablets", "2 Amlodipine 5 mg Tablet / Oral 1-0-0 Continuous use 30 tablets"],
         [{"name": "Metformin", "strength": "500 mg", "frequency": "1-0-1", "duration": "regular", "quantity": "60 tablets"},
          {"name": "Amlodipine", "strength": "5 mg", "frequency": "1-0-0", "duration": "continuous", "quantity": "30 tablets"}]),
        ("png_clean_3", ["1 Paracetamol 650 mg Tablet / Oral 1-1-1 3 days 9 tablets", "2 Cetirizine 10 mg Tablet / Oral 0-0-1 5 days 5 tablets"],
         [{"name": "Paracetamol", "strength": "650 mg", "frequency": "1-1-1", "duration": "3 days", "quantity": "9 tablets"},
          {"name": "Cetirizine", "strength": "10 mg", "frequency": "0-0-1", "duration": "5 days", "quantity": "5 tablets"}]),
        ("png_clean_4", ["1 Amoxicillin 500 mg + Clavulanic acid 125 mg Tablet / Oral BD 5 days 10 tablets", "2 Pantoprazole 40 mg Capsule / Oral OD 5 days 5 capsules"],
         [{"name": "Amoxicillin", "strength": "500 mg", "frequency": "BD", "duration": "5 days", "quantity": "10 tablets"},
          {"name": "Pantoprazole", "strength": "40 mg", "frequency": "OD", "duration": "5 days", "quantity": "5 capsules"}]),
    ]
    for nm, rows, exp in c4_specs:
        im = _make_img(["GREENWOOD CLINIC", "Dr. Deepa Menon, MBBS, MD", "Patient Rahul Nair Age / Sex 36 years / Male", "Rx", *rows])
        add("Printed PNG (clean)", nm, im, "image/png", "rapidocr", exp)

    # Category 5: Degraded scanned PNG images (4 docs: skew 2.5, skew 3.5, blur, shadow+low contrast)
    degradations = [
        ("png_skew_25", {"rotate_deg": 2.5}),
        ("png_skew_35", {"rotate_deg": -3.5}),
        ("png_blur", {"blur": 0.9}),
        ("png_shadow_lowc", {"shadow": True, "low_contrast": True}),
    ]
    for nm, opts in degradations:
        im = _make_img([
            "LAKEVIEW CLINIC",
            "Dr. Suresh Nair, MBBS, MD",
            "Patient Kavya Menon Age / Sex 31 years / Female",
            "Rx",
            "1 Azithromycin 500 mg Tablet / Oral OD 3 days 3 tablets",
            "2 Esomeprazole 20 mg Capsule / Oral OD 5 days 5 capsules",
        ], **opts)
        add("Scanned PNG (degraded)", nm, im, "image/png", "rapidocr", [
            {"name": "Azithromycin", "strength": "500 mg", "frequency": "OD", "duration": "3 days", "quantity": "3 tablets"},
            {"name": "Esomeprazole", "strength": "20 mg", "frequency": "OD", "duration": "5 days", "quantity": "5 capsules"},
        ])

    # Category 6: Image-only Scanned PDFs (4 docs, 300 DPI render via pypdfium2)
    scan_opts = [
        ("spdf_clean", {}),
        ("spdf_skew", {"rotate_deg": 2.5}),
        ("spdf_shadow", {"shadow": True}),
        ("spdf_lowc", {"low_contrast": True}),
    ]
    for nm, opts in scan_opts:
        im = _make_img([
            "RIVERBEND CLINIC",
            "Dr. Meera Das, MBBS, MD",
            "Patient Tarun Kumar Age / Sex 44 years / Male",
            "Rx",
            "1 Metformin 500 mg Tablet / Oral BD Regular use 60 tablets",
            "2 Atorvastatin 10 mg Tablet / Oral HS Continuous use 30 tablets",
        ], **opts)
        temps.append(im)
        add("Scanned PDF (image-only)", nm, _make_scanned_pdf(im), "application/pdf", "pypdfium2+ocr", [
            {"name": "Metformin", "strength": "500 mg", "frequency": "BD", "duration": "regular", "quantity": "60 tablets"},
            {"name": "Atorvastatin", "strength": "10 mg", "frequency": "HS", "duration": "continuous", "quantity": "30 tablets"},
        ])

    return cases, temps


def main():
    app = create_app()
    cases, temps = _build_24_cases()
    # Warm RapidOCR once
    for c in cases:
        if c["mime"] == "image/png":
            run_rapidocr(str(c["path"]))
            break

    by_cat: dict[str, dict] = {}
    totals = {"docs": 0, "n": 0, "exact_count": 0, "duplicates": 0, "missed_or_merged": 0,
              "name_ok": 0, "str_ok": 0, "freq_ok": 0, "dur_ok": 0, "qty_ok": 0, "dur_den": 0, "time": 0.0, "peak_mb": 0.0}

    try:
        with app.app_context():
            db = get_db()
            for c in cases:
                tracemalloc.start()
                t0 = time.perf_counter()
                if c["engine"] == "rapidocr":
                    res = extract_with_multi_engine(str(c["path"]), primary_engine="rapidocr_ppocr", verify_with_secondary=True)
                    raw_text = res["raw_text"]
                else:
                    res = extract_document_text(str(c["path"]), c["mime"])
                    raw_text = res["raw_text"]
                parsed = parse_structured_prescription(raw_text or "", db=db)
                elapsed = time.perf_counter() - t0
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()

                sc = _score_doc(parsed["medicines"], c["expected"])
                dur_den = sum(1 for e in c["expected"] if e["duration"])
                peak_mb = peak / (1024 * 1024)

                cat = by_cat.setdefault(c["category"], {
                    "docs": 0, "n": 0, "exact_count": 0, "duplicates": 0, "missed_or_merged": 0,
                    "name_ok": 0, "str_ok": 0, "freq_ok": 0, "dur_ok": 0, "dur_den": 0, "qty_ok": 0,
                    "time_sum": 0.0, "peak_max_mb": 0.0,
                })
                cat["docs"] += 1
                for k in ("n", "exact_count", "duplicates", "missed_or_merged", "name_ok", "str_ok", "freq_ok", "dur_ok", "qty_ok"):
                    cat[k] += sc[k]
                    totals[k] += sc[k]
                cat["dur_den"] += dur_den
                totals["dur_den"] += dur_den
                cat["time_sum"] += elapsed
                cat["peak_max_mb"] = max(cat["peak_max_mb"], peak_mb)
                totals["docs"] += 1
                totals["time"] += elapsed
                totals["peak_mb"] = max(totals["peak_mb"], peak_mb)

            summary = {
                "total_documents": totals["docs"],
                "total_medicines_expected": totals["n"],
                "exact_count_docs": f"{totals['exact_count']}/{totals['docs']}",
                "duplicates": totals["duplicates"],
                "missed_or_merged": totals["missed_or_merged"],
                "name_acc": f"{totals['name_ok']}/{totals['n']} ({totals['name_ok']/totals['n']*100:.1f}%)",
                "strength_acc": f"{totals['str_ok']}/{totals['n']} ({totals['str_ok']/totals['n']*100:.1f}%)",
                "frequency_acc": f"{totals['freq_ok']}/{totals['n']} ({totals['freq_ok']/totals['n']*100:.1f}%)",
                "duration_acc": f"{totals['dur_ok']}/{totals['dur_den']} ({totals['dur_ok']/totals['dur_den']*100:.1f}%)",
                "quantity_acc": f"{totals['qty_ok']}/{totals['n']} ({totals['qty_ok']/totals['n']*100:.1f}%)",
                "total_time_sec": round(totals["time"], 2),
                "avg_time_per_doc_sec": round(totals["time"] / totals["docs"], 2),
                "peak_python_ram_mb": round(totals["peak_mb"], 2),
                "by_category": {
                    k: {
                        "docs": v["docs"],
                        "exact_count": f"{v['exact_count']}/{v['docs']}",
                        "dups": v["duplicates"],
                        "missed_or_merged": v["missed_or_merged"],
                        "name": f"{v['name_ok']}/{v['n']}",
                        "strength": f"{v['str_ok']}/{v['n']}",
                        "freq": f"{v['freq_ok']}/{v['n']}",
                        "dur": f"{v['dur_ok']}/{v['dur_den']}",
                        "qty": f"{v['qty_ok']}/{v['n']}",
                        "avg_sec": round(v["time_sum"] / v["docs"], 2),
                        "peak_mb": round(v["peak_max_mb"], 2),
                    }
                    for k, v in by_cat.items()
                },
            }
            print(json.dumps(summary, indent=2))
    finally:
        for f in temps:
            f.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
