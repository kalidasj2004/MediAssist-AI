"""Intelligent Medical Report Understanding engine:
1. Automatic laboratory test categorization (10 clinical panels).
2. Related-parameter pattern analysis (never diagnoses).
3. Structured plain-English AI Medical Report Summary + Questions for Your Doctor.
4. Safe Previous vs. Current report comparison (strict unit matching).

Safety guarantee:
- Based ONLY on actually extracted & stored report data.
- Never invents values, reference ranges, symptoms, or diagnoses.
"""

from __future__ import annotations

import re

CATEGORY_DEFS: list[tuple[str, str, list[str]]] = [
    (
        "abs_diff",
        "Absolute Differential Count",
        ["abs", "absolute neutrophil", "absolute lymphocyte", "absolute monocyte", "absolute eosinophil", "absolute basophil", "anc", "alc"],
    ),
    (
        "diff_wbc",
        "Differential WBC Count",
        ["neutrophil", "lymphocyte", "monocyte", "eosinophil", "basophil", "polymorph"],
    ),
    (
        "platelet",
        "Platelet Profile",
        ["platelet", "plt", "mpv", "pdw", "pct", "plateletcrit"],
    ),
    (
        "rbc_indices",
        "Red Blood Cell Indices",
        ["mcv", "mch", "mchc", "rdw-cv", "rdw-sd", "rdw"],
    ),
    (
        "cbc",
        "Complete Blood Count",
        [
            "haemoglobin", "hemoglobin", "hgb", "hb", "rbc", "red blood cell", "wbc",
            "white blood cell", "total count", "tlc", "leucocyte", "leukocyte",
            "hematocrit", "haematocrit", "pcv", "esr",
        ],
    ),
    (
        "lft",
        "Liver Function Tests (LFT)",
        [
            "alt", "sgpt", "ast", "sgot", "alp", "alkaline phosphatase", "bilirubin",
            "ggt", "gamma gt", "albumin", "globulin", "total protein", "a/g ratio",
            "liver",
        ],
    ),
    (
        "kft",
        "Kidney Function Tests (KFT)",
        [
            "creatinine", "urea", "bun", "blood urea", "egfr", "gfr", "uric acid",
            "cystatin", "kidney", "renal",
        ],
    ),
    (
        "lipid",
        "Lipid Profile",
        [
            "total cholesterol", "cholesterol", "ldl", "hdl", "triglyceride", "vldl",
            "non-hdl", "chol/hdl", "lipid",
        ],
    ),
    (
        "thyroid",
        "Thyroid Function Tests",
        ["tsh", "free t3", "free t4", "ft3", "ft4", "total t3", "total t4", "t3", "t4", "thyroid"],
    ),
    (
        "glucose",
        "Blood Glucose & Diabetes Indicators",
        [
            "glucose", "blood sugar", "fasting blood sugar", "fbs", "fpg", "ppbs",
            "rbs", "post prandial", "hba1c", "a1c", "glycated hemoglobin", "insulin",
        ],
    ),
    (
        "electrolytes",
        "Electrolytes",
        ["sodium", "potassium", "chloride", "bicarbonate", "calcium", "magnesium", "phosphorus", "phosphate"],
    ),
    (
        "vitamins",
        "Vitamins & Minerals",
        ["vitamin d", "25-oh", "vitamin b12", "b12", "folate", "folic acid", "iron", "ferritin", "tibc", "zinc"],
    ),
    (
        "urine",
        "Urine Analysis",
        ["urine", "pus cell", "epithelial", "specific gravity", "ketone", "nitrite", "urobilinogen", "microalbumin"],
    ),
]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9/\- ]", " ", (text or "").lower())).strip()


def _matches_alias(name_norm: str, alias: str) -> bool:
    if len(alias) <= 3:
        return bool(re.search(rf"\b{re.escape(alias)}\b", name_norm))
    return alias in name_norm


def categorize_lab_test(test_name: str) -> tuple[str, str]:
    """Return (category_key, category_title) for a laboratory test name."""
    n = _norm(test_name)
    if not n:
        return "other", "Other Laboratory Investigations"
    for key, title, aliases in CATEGORY_DEFS:
        for alias in aliases:
            if _matches_alias(n, alias):
                return key, title
    return "other", "Other Laboratory Investigations"


def group_results_by_category(results: list[dict]) -> list[dict]:
    """Group serialized report results into meaningful clinical categories."""
    buckets: dict[str, dict] = {}
    order = [k for k, _, _ in CATEGORY_DEFS] + ["other"]
    titles = {k: t for k, t, _ in CATEGORY_DEFS}
    titles["other"] = "Other Laboratory Investigations"

    for r in results:
        key, title = categorize_lab_test(r.get("test_name", ""))
        if key not in buckets:
            buckets[key] = {
                "key": key,
                "title": title,
                "total": 0,
                "normal_count": 0,
                "above_count": 0,
                "below_count": 0,
                "critical_count": 0,
                "verification_count": 0,
                "range_unavailable_count": 0,
                "tests": [],
            }
        b = buckets[key]
        b["total"] += 1
        status = r.get("comparison_status")
        alert = r.get("alert_level")
        if alert == "critical":
            b["critical_count"] += 1
        if status in ("within_range", "normal"):
            b["normal_count"] += 1
        elif status == "above_range":
            b["above_count"] += 1
        elif status == "below_range":
            b["below_count"] += 1
        elif status == "reference_range_unavailable":
            b["range_unavailable_count"] += 1
        else:
            b["verification_count"] += 1
        b["tests"].append(r)

    return [buckets[k] for k in order if k in buckets]


PANEL_RELATIONSHIPS: list[dict] = [
    {
        "key": "cbc",
        "title": "Red Blood Cell & Blood Count Relationship",
        "description": (
            "Haemoglobin, RBC, Hematocrit (PCV), MCV, MCH, and MCHC are interpreted together "
            "to evaluate oxygen-carrying capacity and red blood cell size or colour. "
            "A single abnormal reading does not establish a diagnosis."
        ),
    },
    {
        "key": "kft",
        "title": "Kidney Function Parameters",
        "description": (
            "Creatinine, Urea/BUN, and eGFR are assessed together to understand kidney filtration "
            "and hydration context. Doctors often consider age, sex, medications, and repeat tests."
        ),
    },
    {
        "key": "lft",
        "title": "Liver Function Parameters",
        "description": (
            "ALT (SGPT), AST (SGOT), ALP, Bilirubin, and Albumin are interpreted together as a "
            "pattern rather than individually, since mild shifts can reflect temporary factors, "
            "medications, or liver-related conditions."
        ),
    },
    {
        "key": "lipid",
        "title": "Lipid Profile Balance",
        "description": (
            "Total Cholesterol, LDL, HDL, and Triglycerides are evaluated together alongside "
            "overall cardiovascular risk factors such as blood pressure, fasting status, and family history."
        ),
    },
    {
        "key": "thyroid",
        "title": "Thyroid Hormone Balance",
        "description": (
            "TSH works inversely with T3 and T4 hormones in a feedback loop, so doctors always "
            "interpret TSH together with T3/T4 and clinical symptoms before reaching conclusions."
        ),
    },
    {
        "key": "glucose",
        "title": "Short-Term vs. Long-Term Blood Sugar",
        "description": (
            "Fasting/random glucose reflects a single moment in time, whereas HbA1c reflects "
            "roughly 2–3 months of average blood sugar. Doctors compare both when evaluating glucose trends."
        ),
    },
]


def analyze_test_relationships(categories: list[dict]) -> list[dict]:
    """Generate honest combined-panel notes only when relevant tests exist in the report."""
    cat_map = {c["key"]: c for c in categories}
    insights = []
    for rel in PANEL_RELATIONSHIPS:
        cat = cat_map.get(rel["key"])
        if not cat:
            continue
        names = [t["test_name"] for t in cat["tests"]]
        abnormal = [t["test_name"] for t in cat["tests"] if t.get("comparison_status") in ("above_range", "below_range")]
        sufficient = len(names) >= 2
        if sufficient:
            note = (
                f"This report includes {len(names)} related tests ({', '.join(names[:5])}). "
                + (
                    f"{len(abnormal)} parameter(s) are outside the supplied reference range ({', '.join(abnormal[:4])}). "
                    if abnormal
                    else "All identified parameters in this group are within the supplied reference ranges. "
                )
                + rel["description"]
            )
        else:
            note = (
                f"Only 1 test from this panel ({names[0]}) was found. "
                "There is insufficient panel information to interpret a broader pattern — "
                "ask your doctor whether additional related tests are needed."
            )
        insights.append(
            {
                "key": rel["key"],
                "title": rel["title"],
                "tests_found": names,
                "abnormal_tests": abnormal,
                "sufficient_data": sufficient,
                "explanation": note,
            }
        )
    return insights


def build_ai_report_summary(report_meta: dict, results: list[dict], categories: list[dict], relationships: list[dict]) -> dict:
    """Build a structured, grounded plain-English summary strictly from extracted data."""
    total = len(results)
    normal = [r for r in results if r.get("comparison_status") in ("within_range", "normal")]
    above = [r for r in results if r.get("comparison_status") == "above_range"]
    below = [r for r in results if r.get("comparison_status") == "below_range"]
    critical = [r for r in results if r.get("alert_level") == "critical"]
    review = [r for r in results if r.get("comparison_status") == "unable_to_determine"]
    no_range = [r for r in results if r.get("comparison_status") == "reference_range_unavailable"]

    if total == 0:
        overview = (
            "No laboratory test values could be reliably extracted from this document. "
            "Check the original extracted text or upload a clearer copy."
        )
    else:
        overview = (
            f"This report contains {total} extracted laboratory test(s) organized into "
            f"{len(categories)} medical category(ies). "
            f"{len(normal)} are within the supplied reference range, "
            f"{len(above)} are above range, {len(below)} are below range"
            + (f", {len(critical)} crossed validated critical thresholds" if critical else "")
            + (f", {len(no_range)} were read cleanly but have no reference range supplied" if no_range else "")
            + (f", and {len(review)} genuinely need review due to unclear/malformed values or ranges." if review else ".")
        )

    doctor_questions: list[str] = []
    for r in critical[:2]:
        doctor_questions.append(
            f"My {r['test_name']} result ({r.get('value_raw')} {r.get('unit') or ''}) triggered a critical alert — how soon should I be evaluated or repeat this test?"
        )
    for r in (above + below)[:4]:
        if r in critical:
            continue
        direction = "above" if r.get("comparison_status") == "above_range" else "below"
        doctor_questions.append(
            f"My {r['test_name']} is {direction} the lab reference range ({r.get('value_raw')} {r.get('unit') or ''}) — what could explain this in my context, and do I need follow-up?"
        )
    if review:
        doctor_questions.append(
            f"Could you confirm the exact values/reference ranges for the {len(review)} item(s) marked Needs Review?"
        )
    if not doctor_questions and total > 0:
        doctor_questions.append(
            "All extracted results appear within the supplied reference ranges — should I keep my current routine check-up schedule?"
        )

    return {
        "overview": overview,
        "abnormal_findings": [
            {
                "test_name": r["test_name"],
                "value": f"{r.get('value_raw') or '—'} {r.get('unit') or ''}".strip(),
                "status": r.get("comparison_status"),
                "alert_level": r.get("alert_level"),
                "ref_text": r.get("ref_text") or "Not supplied",
            }
            for r in (critical + [x for x in (above + below) if x not in critical])
        ],
        "review_items": [r["test_name"] for r in review],
        "related_patterns": [rel["title"] for rel in relationships if rel["sufficient_data"]],
        "doctor_questions": doctor_questions[:6],
        "disclaimer": (
            "This summary is generated strictly from extracted laboratory values for educational "
            "understanding. It is not a medical diagnosis and should never replace advice from your doctor."
        ),
    }


def _norm_unit(unit: str | None) -> str:
    return re.sub(r"\s+", "", (unit or "").lower()).replace("μ", "u")


def compare_reports(prev_report: dict, curr_report: dict) -> dict:
    """Safely compare two reports belonging to the same user (exact unit match only)."""
    prev_map: dict[str, dict] = {}
    for r in prev_report.get("results", []):
        key = _norm(r.get("test_name", ""))
        if key:
            prev_map[key] = r

    rows = []
    skipped_unit_mismatch = []
    for curr in curr_report.get("results", []):
        key = _norm(curr.get("test_name", ""))
        prev = prev_map.get(key)
        if not prev:
            continue
        p_unit = _norm_unit(prev.get("unit"))
        c_unit = _norm_unit(curr.get("unit"))
        if p_unit and c_unit and p_unit != c_unit:
            skipped_unit_mismatch.append(
                f"{curr['test_name']} ({prev.get('unit')} vs {curr.get('unit')})"
            )
            continue

        p_val = prev.get("value_num")
        c_val = curr.get("value_num")
        diff = None
        pct = None
        trend = "unchanged"
        if p_val is not None and c_val is not None:
            diff = round(c_val - p_val, 2)
            if p_val != 0:
                pct = round((diff / abs(p_val)) * 100.0, 1)
            if diff > 0:
                trend = "increased"
            elif diff < 0:
                trend = "decreased"

        rows.append(
            {
                "test_name": curr["test_name"],
                "unit": curr.get("unit") or prev.get("unit") or "",
                "previous_value": prev.get("value_raw"),
                "current_value": curr.get("value_raw"),
                "previous_num": p_val,
                "current_num": c_val,
                "difference": diff,
                "percent_change": pct,
                "trend": trend,
                "previous_ref": prev.get("ref_text") or "Not supplied",
                "current_ref": curr.get("ref_text") or "Not supplied",
                "previous_status": prev.get("comparison_status"),
                "current_status": curr.get("comparison_status"),
            }
        )

    return {
        "previous_report": {
            "id": prev_report["id"],
            "title": prev_report["title"],
            "report_date": prev_report.get("report_date") or prev_report.get("created_at"),
        },
        "current_report": {
            "id": curr_report["id"],
            "title": curr_report["title"],
            "report_date": curr_report.get("report_date") or curr_report.get("created_at"),
        },
        "comparisons": rows,
        "skipped_unit_mismatch": skipped_unit_mismatch,
        "note": (
            "A numerical increase or decrease does not automatically mean better or worse health. "
            "Always interpret trends with your doctor alongside the supplied reference ranges."
        ),
    }
