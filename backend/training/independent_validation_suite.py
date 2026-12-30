"""Independent 16-image unseen OCR stress-test validation for MediAssist AI.

IMPORTANT:
- Uses completely different clinics, doctors, patients, fonts, layouts, and medicines
  that were NOT used during development or tuning.
- Evaluates: medicine_count, name, strength, dosage_form/quantity, frequency, duration,
  instructions, CER, selected_engine, selection_reason, processing_time_sec, peak_py_mb.
- Categorizes every failure case honestly without modifying production code.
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

from app import create_app
from app.database import get_db
from app.services.multi_ocr_service import extract_with_multi_engine
from app.services.prescription_extractor import parse_structured_prescription


def _pick_font(size: int, bold: bool = False, serif: bool = False):
    candidates = (
        [r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\timesbd.ttf"]
        if (serif and bold) else
        [r"C:\Windows\Fonts\georgia.ttf", r"C:\Windows\Fonts\times.ttf"]
        if serif else
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf"]
        if bold else
        [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"]
    )
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _cer(ref: str, hyp: str) -> float:
    r, h = ref.lower().strip(), hyp.lower().strip()
    if not r:
        return 0.0 if not h else 1.0
    dp = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        prev, dp[0] = dp[0], i
        for j, hc in enumerate(h, 1):
            cur = dp[j]
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + (0 if rc == hc else 1))
            prev = cur
    return dp[-1] / len(r)


def _norm(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def _render_rx(
    lines: list[str],
    *,
    width: int = 1280,
    font_size: int = 21,
    header_size: int = 28,
    serif: bool = False,
    rotate_deg: float = 0.0,
    blur: float = 0.0,
    shadow_diag: bool = False,
    low_contrast: bool = False,
    stamp: bool = False,
    jpeg_quality: int | None = None,
    noise_std: float = 0.0,
) -> Path:
    h = 160 + len(lines) * int(font_size * 2.2)
    img = Image.new("RGB", (width, h), (255, 255, 255))
    d = ImageDraw.Draw(img)
    y = 48
    for i, ln in enumerate(lines):
        f = _pick_font(header_size if i == 0 else font_size, bold=(i <= 1), serif=serif)
        d.text((54, y), ln, fill=(20, 20, 20), font=f)
        y += int((header_size if i == 0 else font_size) * 2.15)

    if stamp:
        overlay = Image.new("RGBA", img.size, (255, 255, 255, 0))
        od = ImageDraw.Draw(overlay)
        od.ellipse((width - 290, 26, width - 70, 146), outline=(28, 72, 148, 110), width=4)
        od.text((width - 255, 72), "VERIFIED RX", fill=(28, 72, 148, 110), font=_pick_font(20, bold=True))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    if shadow_diag:
        arr = np.array(img, dtype=np.float32)
        yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
        grad = 0.56 + 0.44 * ((xx / max(arr.shape[1], 1)) * 0.6 + (yy / max(arr.shape[0], 1)) * 0.4)
        arr = np.clip(arr * grad[:, :, None], 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)

    if low_contrast:
        arr = np.array(img, dtype=np.float32)
        arr = np.clip(arr * 0.5 + 108.0, 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)

    if noise_std > 0:
        arr = np.array(img, dtype=np.float32)
        rng = np.random.default_rng(42)
        arr = np.clip(arr + rng.normal(0, noise_std, arr.shape), 0, 255).astype(np.uint8)
        img = Image.fromarray(arr)

    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(radius=blur))

    if abs(rotate_deg) > 0.1:
        img = img.rotate(rotate_deg, expand=True, fillcolor=(238, 238, 238))

    ext = ".jpg" if jpeg_quality is not None else ".png"
    tf = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    p = Path(tf.name)
    tf.close()
    if jpeg_quality is not None:
        img.save(str(p), format="JPEG", quality=jpeg_quality)
    else:
        img.save(str(p), format="PNG")
    return p


def _build_16_unseen_cases() -> tuple[list[dict], list[Path]]:
    temps: list[Path] = []
    cases: list[dict] = []

    def add(cat: str, doc_id: str, lines: list[str], exp: list[dict], **render_opts):
        p = _render_rx(lines, **render_opts)
        temps.append(p)
        cases.append({"category": cat, "doc": doc_id, "path": p, "expected": exp, "gt_text": "\n".join(lines)})

    # 1. Serif fonts & varied header layouts (4 images)
    add("Serif & Varied Font", "serif_1", [
        "NORTHSIDE MEDICAL CENTRE",
        "Dr. Harish Kulkarni, MBBS, MD",
        "Registration No.: MH-55320",
        "Patient Nisha Patel Age / Sex 39 years / Female",
        "Rx",
        "1. Tab Losartan 50 mg OD Continuous use 30 tablets after food",
        "2. Tab Rabeprazole 20 mg OD 7 days 7 tablets before food",
    ], [
        {"name": "Losartan", "strength": "50 mg", "freq": "OD", "dur": "continuous", "qty": "30 tablets", "inst": "after food"},
        {"name": "Rabeprazole", "strength": "20 mg", "freq": "OD", "dur": "7 days", "qty": "7 tablets", "inst": "before food"},
    ], serif=True)

    add("Serif & Varied Font", "serif_2", [
        "ORCHID HOSPITAL",
        "Dr. Anjali Desai, MBBS, DNB",
        "Patient Manoj Verma Age / Sex 54 years / Male",
        "Rx",
        "1. Tab Clopidogrel 75 mg OD Ongoing medication 30 tablets after food",
        "2. Tab Furosemide 40 mg OD Until next review 15 tablets",
    ], [
        {"name": "Clopidogrel", "strength": "75 mg", "freq": "OD", "dur": "ongoing", "qty": "30 tablets", "inst": "after food"},
        {"name": "Furosemide", "strength": "40 mg", "freq": "OD", "dur": "until next review", "qty": "15 tablets", "inst": ""},
    ], serif=True, font_size=18, header_size=30)

    add("Serif & Varied Font", "small_font_1", [
        "HARMONY CLINIC",
        "Dr. Siddharth Bose, MBBS, MS",
        "Patient Rekha Sen Age / Sex 47 years / Female",
        "Rx",
        "1. Tab Thyroxine 50 mcg OD Regular use 30 tablets before food",
        "2. Tab Gliclazide 80 mg BD Regular use 60 tablets before food",
    ], [
        {"name": "Thyroxine", "strength": "50 mcg", "freq": "OD", "dur": "regular", "qty": "30 tablets", "inst": "before food"},
        {"name": "Gliclazide", "strength": "80 mg", "freq": "BD", "dur": "regular", "qty": "60 tablets", "inst": "before food"},
    ], font_size=16, header_size=26)

    add("Serif & Varied Font", "combo_font_1", [
        "WESTEND HEART CARE",
        "Dr. Prakash Nair, MBBS, DM",
        "Patient Ramesh Rao Age / Sex 62 years / Male",
        "Rx",
        "1. Tab Telmisartan 40 mg + Amlodipine 5 mg OD Continuous use 30 tablets after food",
        "2. Tab Ibuprofen 400 mg SOS 3 days 6 tablets after food",
    ], [
        {"name": "Telmisartan", "strength": "40 mg", "freq": "OD", "dur": "continuous", "qty": "30 tablets", "inst": "after food"},
        {"name": "Ibuprofen", "strength": "400 mg", "freq": "SOS", "dur": "3 days", "qty": "6 tablets", "inst": "after food"},
    ], serif=True, font_size=20)

    # 2. Mobile camera-style: diagonal shadow + JPEG compression + tilt (4 images)
    add("Mobile Camera Sim", "cam_1", [
        "CRESCENT CLINIC",
        "Dr. Fatima Sheikh, MBBS, MD",
        "Patient Imran Ali Age / Sex 33 years / Male",
        "Rx",
        "1. Tab Cefixime 200 mg BD 5 days 10 tablets after food",
        "2. Cap Doxycycline 100 mg BD 7 days 14 capsules after food",
    ], [
        {"name": "Cefixime", "strength": "200 mg", "freq": "BD", "dur": "5 days", "qty": "10 tablets", "inst": "after food"},
        {"name": "Doxycycline", "strength": "100 mg", "freq": "BD", "dur": "7 days", "qty": "14 capsules", "inst": "after food"},
    ], shadow_diag=True, rotate_deg=3.2, jpeg_quality=55)

    add("Mobile Camera Sim", "cam_2", [
        "BAYSIDE HEALTHCARE",
        "Dr. Kavitha Iyer, MBBS, MD",
        "Patient Arun Pillai Age / Sex 41 years / Male",
        "Rx",
        "1. Tab Losartan 50 mg 1-0-0 Regular use 30 tablets",
        "2. Tab Rabeprazole 20 mg 1-0-0 5 days 5 tablets before food",
    ], [
        {"name": "Losartan", "strength": "50 mg", "freq": "1-0-0", "dur": "regular", "qty": "30 tablets", "inst": ""},
        {"name": "Rabeprazole", "strength": "20 mg", "freq": "1-0-0", "dur": "5 days", "qty": "5 tablets", "inst": "before food"},
    ], shadow_diag=True, rotate_deg=-4.0, jpeg_quality=50, noise_std=6.0)

    add("Mobile Camera Sim", "cam_3", [
        "HIGHLAND HOSPITAL",
        "Dr. Naveen Gupta, MBBS, MD",
        "Patient Pooja Das Age / Sex 29 years / Female",
        "Rx",
        "1. Tab Azithromycin 500 mg OD 3 days 3 tablets after food",
        "2. Tab Cetirizine 10 mg HS 5 days 5 tablets at bedtime",
    ], [
        {"name": "Azithromycin", "strength": "500 mg", "freq": "OD", "dur": "3 days", "qty": "3 tablets", "inst": "after food"},
        {"name": "Cetirizine", "strength": "10 mg", "freq": "HS", "dur": "5 days", "qty": "5 tablets", "inst": "at bedtime"},
    ], shadow_diag=True, rotate_deg=5.0, blur=0.8, jpeg_quality=52)

    add("Mobile Camera Sim", "cam_4", [
        "PALM GROVE CLINIC",
        "Dr. George Thomas, MBBS, MS",
        "Patient Maya Nair Age / Sex 50 years / Female",
        "Rx",
        "1. Tab Metformin 500 mg 1-0-1 Regular use 60 tablets after food",
        "2. Tab Atorvastatin 10 mg 0-0-1 Continuous use 30 tablets after food",
    ], [
        {"name": "Metformin", "strength": "500 mg", "freq": "1-0-1", "dur": "regular", "qty": "60 tablets", "inst": "after food"},
        {"name": "Atorvastatin", "strength": "10 mg", "freq": "0-0-1", "dur": "continuous", "qty": "30 tablets", "inst": "after food"},
    ], shadow_diag=True, noise_std=9.0, jpeg_quality=45)

    # 3. Stamps & overlapping seals (4 images)
    add("Stamp & Seal", "stamp_1", [
        "VALLEY CLINIC",
        "Dr. Ashok Kumar, MBBS, MD",
        "Patient Deepa Rao Age / Sex 36 years / Female",
        "Rx",
        "1. Tab Cefixime 200 mg BD 5 days 10 tablets after food",
        "2. Tab Ibuprofen 400 mg TDS 3 days 9 tablets after food",
    ], [
        {"name": "Cefixime", "strength": "200 mg", "freq": "BD", "dur": "5 days", "qty": "10 tablets", "inst": "after food"},
        {"name": "Ibuprofen", "strength": "400 mg", "freq": "TDS", "dur": "3 days", "qty": "9 tablets", "inst": "after food"},
    ], stamp=True)

    add("Stamp & Seal", "stamp_2", [
        "CITYCARE PHARMACY CLINIC",
        "Dr. Reena Joseph, MBBS, DNB",
        "Patient Ajith Kumar Age / Sex 44 years / Male",
        "Rx",
        "1. Cap Doxycycline 100 mg BD 7 days 14 capsules after food",
        "2. Tab Rabeprazole 20 mg OD 7 days 7 tablets before food",
    ], [
        {"name": "Doxycycline", "strength": "100 mg", "freq": "BD", "dur": "7 days", "qty": "14 capsules", "inst": "after food"},
        {"name": "Rabeprazole", "strength": "20 mg", "freq": "OD", "dur": "7 days", "qty": "7 tablets", "inst": "before food"},
    ], stamp=True, rotate_deg=2.2)

    add("Stamp & Seal", "stamp_3", [
        "MERCY CLINIC",
        "Dr. Sunil Menon, MBBS, MD",
        "Patient Latha Nair Age / Sex 58 years / Female",
        "Rx",
        "1. Tab Clopidogrel 75 mg OD Continuous use 30 tablets after food",
        "2. Tab Losartan 50 mg OD Continuous use 30 tablets",
    ], [
        {"name": "Clopidogrel", "strength": "75 mg", "freq": "OD", "dur": "continuous", "qty": "30 tablets", "inst": "after food"},
        {"name": "Losartan", "strength": "50 mg", "freq": "OD", "dur": "continuous", "qty": "30 tablets", "inst": ""},
    ], stamp=True, shadow_diag=True)

    add("Stamp & Seal", "stamp_4", [
        "PRIME MEDICAL CENTRE",
        "Dr. Rekha Sharma, MBBS, MD",
        "Patient Vivek Jain Age / Sex 31 years / Male",
        "Rx",
        "1. Tab Furosemide 40 mg OD Until next review 10 tablets",
        "2. Tab Pantoprazole 40 mg OD 10 days 10 tablets before food",
    ], [
        {"name": "Furosemide", "strength": "40 mg", "freq": "OD", "dur": "until next review", "qty": "10 tablets", "inst": ""},
        {"name": "Pantoprazole", "strength": "40 mg", "freq": "OD", "dur": "10 days", "qty": "10 tablets", "inst": "before food"},
    ], stamp=True, low_contrast=True)

    # 4. Heavy degradation: faded thermal / strong blur / noise (4 images)
    add("Heavy Degradation", "deg_blur_1", [
        "SUNLIT CLINIC",
        "Dr. Mohan Das, MBBS, MD",
        "Patient Tara Menon Age / Sex 27 years / Female",
        "Rx",
        "1. Tab Paracetamol 650 mg TDS 3 days 9 tablets after food",
        "2. Tab Cetirizine 10 mg HS 5 days 5 tablets",
    ], [
        {"name": "Paracetamol", "strength": "650 mg", "freq": "TDS", "dur": "3 days", "qty": "9 tablets", "inst": "after food"},
        {"name": "Cetirizine", "strength": "10 mg", "freq": "HS", "dur": "5 days", "qty": "5 tablets", "inst": ""},
    ], blur=1.15)

    add("Heavy Degradation", "deg_faded_1", [
        "THERMAL CARE CLINIC",
        "Dr. Anil Verma, MBBS, MS",
        "Patient Dev Kumar Age / Sex 49 years / Male",
        "Rx",
        "1. Tab Amlodipine 5 mg OD Regular use 30 tablets",
        "2. Tab Telmisartan 40 mg OD Regular use 30 tablets",
    ], [
        {"name": "Amlodipine", "strength": "5 mg", "freq": "OD", "dur": "regular", "qty": "30 tablets", "inst": ""},
        {"name": "Telmisartan", "strength": "40 mg", "freq": "OD", "dur": "regular", "qty": "30 tablets", "inst": ""},
    ], low_contrast=True, noise_std=5.0)

    add("Heavy Degradation", "deg_noise_1", [
        "RURAL HEALTH CLINIC",
        "Dr. Gita Rao, MBBS",
        "Patient Ravi Kumar Age / Sex 37 years / Male",
        "Rx",
        "1. Tab Azithromycin 500 mg OD 3 days 3 tablets after food",
        "2. Tab Ibuprofen 400 mg BD 3 days 6 tablets after food",
    ], [
        {"name": "Azithromycin", "strength": "500 mg", "freq": "OD", "dur": "3 days", "qty": "3 tablets", "inst": "after food"},
        {"name": "Ibuprofen", "strength": "400 mg", "freq": "BD", "dur": "3 days", "qty": "6 tablets", "inst": "after food"},
    ], noise_std=14.0, rotate_deg=-2.8)

    add("Heavy Degradation", "deg_rot_6", [
        "EASTSIDE CLINIC",
        "Dr. Joseph Kurian, MBBS, MD",
        "Patient Nita Thomas Age / Sex 43 years / Female",
        "Rx",
        "1. Tab Metformin 500 mg BD Regular use 60 tablets after food",
        "2. Tab Gliclazide 80 mg BD Regular use 60 tablets before food",
    ], [
        {"name": "Metformin", "strength": "500 mg", "freq": "BD", "dur": "regular", "qty": "60 tablets", "inst": "after food"},
        {"name": "Gliclazide", "strength": "80 mg", "freq": "BD", "dur": "regular", "qty": "60 tablets", "inst": "before food"},
    ], rotate_deg=6.0)

    return cases, temps


def main():
    app = create_app()
    cases, temps = _build_16_unseen_cases()
    # Warm RapidOCR once
    extract_with_multi_engine(str(cases[0]["path"]), primary_engine="rapidocr_ppocr", verify_with_secondary=False)

    totals = {"docs": 0, "exact_count": 0, "n": 0, "name": 0, "str": 0, "freq": 0, "dur": 0, "qty": 0, "inst": 0, "inst_den": 0, "time": 0.0, "peak_mb": 0.0, "cer_sum": 0.0}
    by_cat: dict[str, dict] = {}
    engines_used: dict[str, int] = {}
    failures: list[dict] = []

    try:
        with app.app_context():
            db = get_db()
            for c in cases:
                tracemalloc.start()
                t0 = time.perf_counter()
                res = extract_with_multi_engine(str(c["path"]), primary_engine="rapidocr_ppocr", verify_with_secondary=True)
                parsed = parse_structured_prescription(res["raw_text"], db=db)
                elapsed = time.perf_counter() - t0
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()

                eng = res["selected_engine"]
                engines_used[eng] = engines_used.get(eng, 0) + 1
                doc_cer = _cer(c["gt_text"], res["raw_text"])
                peak_mb = peak / (1024 * 1024)

                got = parsed["medicines"]
                exp = c["expected"]
                exact_cnt = int(len(got) == len(exp))
                cat = by_cat.setdefault(c["category"], {"docs": 0, "exact_count": 0, "n": 0, "name": 0, "str": 0, "freq": 0, "dur": 0, "qty": 0, "inst": 0, "inst_den": 0, "cer": 0.0, "time": 0.0})
                cat["docs"] += 1
                cat["exact_count"] += exact_cnt
                cat["cer"] += doc_cer
                cat["time"] += elapsed
                totals["docs"] += 1
                totals["exact_count"] += exact_cnt
                totals["cer_sum"] += doc_cer
                totals["time"] += elapsed
                totals["peak_mb"] = max(totals["peak_mb"], peak_mb)

                used_idx = set()
                for e in exp:
                    totals["n"] += 1
                    cat["n"] += 1
                    if e["inst"]:
                        totals["inst_den"] += 1
                        cat["inst_den"] += 1
                    match_i = None
                    for i, g in enumerate(got):
                        if i in used_idx:
                            continue
                        if _norm(e["name"]) in _norm(g.get("medicine_name", "")) or _norm(e["name"]) in _norm(g.get("raw_text", "")):
                            match_i = i
                            break
                    if match_i is None:
                        failures.append({"doc": c["doc"], "category": c["category"], "engine": eng, "reason": res["selection_reason"], "issue": f"missed medicine: {e['name']}", "cer": round(doc_cer, 3)})
                        continue
                    used_idx.add(match_i)
                    g = got[match_i]
                    totals["name"] += 1
                    cat["name"] += 1
                    for key, gkey in (("str", "strength"), ("freq", "frequency"), ("dur", "duration"), ("qty", "dosage")):
                        ek = "str" if key == "str" else key
                        exp_val = e["strength"] if key == "str" else e[key]
                        if _norm(exp_val) in _norm(g.get(gkey, "")):
                            totals[ek] += 1
                            cat[ek] += 1
                        else:
                            failures.append({"doc": c["doc"], "category": c["category"], "engine": eng, "reason": res["selection_reason"], "issue": f"{e['name']} {gkey}: expected={exp_val!r} got={g.get(gkey)!r}", "cer": round(doc_cer, 3)})
                    if e["inst"]:
                        if _norm(e["inst"]) in _norm(g.get("instructions", "")):
                            totals["inst"] += 1
                            cat["inst"] += 1
                        else:
                            failures.append({"doc": c["doc"], "category": c["category"], "engine": eng, "reason": res["selection_reason"], "issue": f"{e['name']} instructions: expected={e['inst']!r} got={g.get('instructions')!r}", "cer": round(doc_cer, 3)})

            print(json.dumps({
                "total_docs": totals["docs"],
                "exact_count_docs": f"{totals['exact_count']}/{totals['docs']}",
                "total_meds": totals["n"],
                "name_acc": f"{totals['name']}/{totals['n']} ({totals['name']/totals['n']*100:.1f}%)",
                "strength_acc": f"{totals['str']}/{totals['n']} ({totals['str']/totals['n']*100:.1f}%)",
                "frequency_acc": f"{totals['freq']}/{totals['n']} ({totals['freq']/totals['n']*100:.1f}%)",
                "duration_acc": f"{totals['dur']}/{totals['n']} ({totals['dur']/totals['n']*100:.1f}%)",
                "quantity_acc": f"{totals['qty']}/{totals['n']} ({totals['qty']/totals['n']*100:.1f}%)",
                "instructions_acc": f"{totals['inst']}/{totals['inst_den']} ({totals['inst']/totals['inst_den']*100:.1f}%)",
                "avg_cer": f"{totals['cer_sum']/totals['docs']*100:.1f}%",
                "engines_selected": engines_used,
                "total_time_sec": round(totals["time"], 2),
                "avg_time_per_doc_sec": round(totals["time"] / totals["docs"], 2),
                "peak_python_ram_mb": round(totals["peak_mb"], 2),
                "by_category": {
                    k: {
                        "exact_count": f"{v['exact_count']}/{v['docs']}",
                        "name": f"{v['name']}/{v['n']}",
                        "str": f"{v['str']}/{v['n']}",
                        "freq": f"{v['freq']}/{v['n']}",
                        "dur": f"{v['dur']}/{v['n']}",
                        "qty": f"{v['qty']}/{v['n']}",
                        "inst": f"{v['inst']}/{v['inst_den']}",
                        "avg_cer": f"{v['cer']/v['docs']*100:.1f}%",
                        "avg_sec": round(v["time"] / v["docs"], 2),
                    }
                    for k, v in by_cat.items()
                },
                "failure_count": len(failures),
                "failures": failures[:20],
            }, indent=2))
    finally:
        for f in temps:
            f.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
