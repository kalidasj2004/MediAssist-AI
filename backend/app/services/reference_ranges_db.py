"""Structured local clinical reference range database with age, sex & unit checks.

Used ONLY as a transparent, clearly labeled fallback when a laboratory report
does NOT print a reference range for a test. Never overrides a valid range
extracted from the uploaded report, and never applies incompatible units or
adult ranges to pediatric patients (< 18 years).

Sources documented per entry (standard public medical references):
- MedlinePlus Medical Encyclopedia (NLM/NIH)
- WHO / Standard Clinical Hematology References
- Mayo Clinic Laboratories Reference Catalog
- American Diabetes Association (ADA) Standards of Care
- American Heart Association (AHA) / NCEP ATP III
- Endocrine Society / American Thyroid Association
"""

from __future__ import annotations

import re

UNIT_FAMILIES: dict[str, set[str]] = {
    "g/dL": {"g/dl", "gm/dl", "g%", "gm%"},
    "%": {"%", "percent"},
    "fL": {"fl"},
    "pg": {"pg"},
    "mg/dL": {"mg/dl"},
    "U/L": {"u/l", "iu/l"},
    "mEq/L": {"meq/l", "mmol/l"},
    "uIU/mL": {"uiu/ml", "miu/l", "µiu/ml", "μiu/ml"},
    "ng/dL": {"ng/dl"},
    "ng/mL": {"ng/ml"},
    "pg/mL": {"pg/ml"},
    "ug/dL": {"ug/dl", "mcg/dl"},
    "g/L": {"g/l"},
    "10^3/uL": {"x10^3/ul", "10^3/ul", "x1043/pl", "x1043/ul", "10^3/pl", "k/ul", "thousand/ul"},
    "10^6/uL": {"x10^6/ul", "10^6/ul", "mill/cumm", "million/cumm", "mill/ul", "m/ul"},
    "sg": {"sg", "specificgravity", ""},
    "pH": {"ph", ""},
}

# Each entry: key, test_name, aliases, low, high, unit, age_group, sex, notes, source
REFERENCE_RANGES: list[dict] = [
    # ---------- 1. Complete Blood Count (CBC) ----------
    {
        "key": "hemoglobin_male", "test_name": "Haemoglobin", "aliases": ["haemoglobin", "hemoglobin", "hgb", "hb"],
        "low": 13.0, "high": 17.0, "unit": "g/dL", "age_group": "adult", "sex": "male",
        "notes": "Adult male reference interval.",
        "source": "MedlinePlus / WHO Adult Hematology Reference",
    },
    {
        "key": "hemoglobin_female", "test_name": "Haemoglobin", "aliases": ["haemoglobin", "hemoglobin", "hgb", "hb"],
        "low": 12.0, "high": 15.5, "unit": "g/dL", "age_group": "adult", "sex": "female",
        "notes": "Adult non-pregnant female reference interval.",
        "source": "MedlinePlus / WHO Adult Hematology Reference",
    },
    {
        "key": "rbc_male", "test_name": "RBC Count", "aliases": ["rbc", "total erythrocyte count", "erythrocyte count", "red blood cell"],
        "low": 4.5, "high": 5.5, "unit": "10^6/uL", "age_group": "adult", "sex": "male",
        "notes": "Adult male reference interval.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "rbc_female", "test_name": "RBC Count", "aliases": ["rbc", "total erythrocyte count", "erythrocyte count", "red blood cell"],
        "low": 3.8, "high": 4.8, "unit": "10^6/uL", "age_group": "adult", "sex": "female",
        "notes": "Adult female reference interval.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "wbc", "test_name": "Total Leucocyte Count (WBC)", "aliases": ["total leucocyte count", "total leukocyte count", "wbc", "tlc", "white blood cell"],
        "low": 4.0, "high": 10.0, "unit": "10^3/uL", "age_group": "adult", "sex": "all",
        "notes": "Standard adult WBC count (4.0–10.0 × 10³/µL).",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "platelets", "test_name": "Platelet Count", "aliases": ["platelet count", "platelets", "plt"],
        "low": 150.0, "high": 410.0, "unit": "10^3/uL", "age_group": "adult", "sex": "all",
        "notes": "Standard adult platelet count (150–410 × 10³/µL).",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "pcv_male", "test_name": "PCV / Hematocrit", "aliases": ["pcv", "p.cv", "hematocrit", "haematocrit", "hct"],
        "low": 40.0, "high": 50.0, "unit": "%", "age_group": "adult", "sex": "male",
        "notes": "Adult male packed cell volume.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "pcv_female", "test_name": "PCV / Hematocrit", "aliases": ["pcv", "p.cv", "hematocrit", "haematocrit", "hct"],
        "low": 36.0, "high": 46.0, "unit": "%", "age_group": "adult", "sex": "female",
        "notes": "Adult female packed cell volume.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "mcv", "test_name": "MCV", "aliases": ["mcv", "m.c.v", "mean corpuscular volume"],
        "low": 80.0, "high": 100.0, "unit": "fL", "age_group": "adult", "sex": "all",
        "notes": "Average red blood cell volume.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "mch", "test_name": "MCH", "aliases": ["mch", "m.c.h", "mean corpuscular hemoglobin"],
        "low": 27.0, "high": 32.0, "unit": "pg", "age_group": "adult", "sex": "all",
        "notes": "Average haemoglobin mass per red blood cell.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "mchc", "test_name": "MCHC", "aliases": ["mchc", "m.c.h.c", "mean corpuscular hemoglobin concentration"],
        "low": 32.0, "high": 36.0, "unit": "g/dL", "age_group": "adult", "sex": "all",
        "notes": "Average haemoglobin concentration in packed red cells.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "rdw_cv", "test_name": "RDW-CV", "aliases": ["rdw", "rdw-cv", "r.d.w. cv", "red cell distribution width"],
        "low": 11.5, "high": 14.5, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Measures variation in red blood cell size.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "mpv", "test_name": "MPV", "aliases": ["mpv", "mean platelet volume"],
        "low": 7.5, "high": 11.5, "unit": "fL", "age_group": "adult", "sex": "all",
        "notes": "Average size of platelets; lab-specific ranges vary slightly.",
        "source": "Standard Clinical Hematology Reference",
    },
    {
        "key": "pct", "test_name": "Plateletcrit (PCT)", "aliases": ["pct", "plateletcrit"],
        "low": 0.17, "high": 0.35, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Volume percentage of platelets in blood; analyzer-specific.",
        "source": "Standard Automated Hematology Analyzer Reference",
    },
    {
        "key": "pdw", "test_name": "PDW", "aliases": ["pdw", "platelet distribution width"],
        "low": 9.0, "high": 17.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Variation in platelet size; analyzer-specific.",
        "source": "Standard Automated Hematology Analyzer Reference",
    },
    {
        "key": "neutrophils", "test_name": "Neutrophils", "aliases": ["neutrophils", "neutrophil", "polymorphs"],
        "low": 40.0, "high": 70.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Percentage of neutrophils in differential WBC count.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "lymphocytes", "test_name": "Lymphocytes", "aliases": ["lymphocytes", "lymphocyte"],
        "low": 20.0, "high": 40.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Percentage of lymphocytes in differential WBC count.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "monocytes", "test_name": "Monocytes", "aliases": ["monocytes", "monocyte"],
        "low": 2.0, "high": 8.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Percentage of monocytes in differential WBC count.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "eosinophils", "test_name": "Eosinophils", "aliases": ["eosinophils", "eosinophil"],
        "low": 1.0, "high": 6.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Percentage of eosinophils in differential WBC count.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },
    {
        "key": "basophils", "test_name": "Basophils", "aliases": ["basophils", "basophil"],
        "low": 0.0, "high": 1.0, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Percentage of basophils in differential WBC count.",
        "source": "MedlinePlus / Standard Clinical Hematology Reference",
    },

    # ---------- 2. Liver Function Tests (LFT) ----------
    {
        "key": "alt", "test_name": "ALT (SGPT)", "aliases": ["alt", "sgpt", "alanine aminotransferase"],
        "low": 7.0, "high": 56.0, "unit": "U/L", "age_group": "adult", "sex": "all",
        "notes": "Ranges vary slightly by laboratory and sex.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "ast", "test_name": "AST (SGOT)", "aliases": ["ast", "sgot", "aspartate aminotransferase"],
        "low": 10.0, "high": 40.0, "unit": "U/L", "age_group": "adult", "sex": "all",
        "notes": "Ranges vary slightly by laboratory.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "alp", "test_name": "Alkaline Phosphatase (ALP)", "aliases": ["alp", "alkaline phosphatase"],
        "low": 44.0, "high": 147.0, "unit": "U/L", "age_group": "adult", "sex": "all",
        "notes": "Higher values are physiologically normal in growing children.",
        "source": "MedlinePlus Lab Tests Information",
    },
    {
        "key": "bilirubin_total", "test_name": "Total Bilirubin", "aliases": ["total bilirubin", "bilirubin total", "bilirubin"],
        "low": 0.1, "high": 1.2, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Standard adult total bilirubin interval.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "albumin", "test_name": "Albumin", "aliases": ["albumin", "serum albumin"],
        "low": 3.4, "high": 5.4, "unit": "g/dL", "age_group": "adult", "sex": "all",
        "notes": "Main blood protein synthesized by the liver.",
        "source": "MedlinePlus Lab Tests Information",
    },

    # ---------- 3. Kidney Function Tests (KFT) ----------
    {
        "key": "creatinine_male", "test_name": "Creatinine", "aliases": ["creatinine", "serum creatinine"],
        "low": 0.7, "high": 1.3, "unit": "mg/dL", "age_group": "adult", "sex": "male",
        "notes": "Adult male serum creatinine reference interval.",
        "source": "MedlinePlus / National Kidney Foundation",
    },
    {
        "key": "creatinine_female", "test_name": "Creatinine", "aliases": ["creatinine", "serum creatinine"],
        "low": 0.6, "high": 1.1, "unit": "mg/dL", "age_group": "adult", "sex": "female",
        "notes": "Adult female serum creatinine reference interval.",
        "source": "MedlinePlus / National Kidney Foundation",
    },
    {
        "key": "urea", "test_name": "Blood Urea", "aliases": ["urea", "blood urea"],
        "low": 15.0, "high": 40.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Standard adult serum urea interval (different from BUN).",
        "source": "Standard Clinical Biochemistry Reference",
    },
    {
        "key": "bun", "test_name": "BUN", "aliases": ["bun", "blood urea nitrogen"],
        "low": 7.0, "high": 20.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Blood Urea Nitrogen reference interval.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "uric_acid_male", "test_name": "Uric Acid", "aliases": ["uric acid", "serum uric acid"],
        "low": 3.5, "high": 7.2, "unit": "mg/dL", "age_group": "adult", "sex": "male",
        "notes": "Adult male reference interval.",
        "source": "MedlinePlus Lab Tests Information",
    },
    {
        "key": "uric_acid_female", "test_name": "Uric Acid", "aliases": ["uric acid", "serum uric acid"],
        "low": 2.6, "high": 6.0, "unit": "mg/dL", "age_group": "adult", "sex": "female",
        "notes": "Adult female reference interval.",
        "source": "MedlinePlus Lab Tests Information",
    },

    # ---------- 4. Lipid Profile ----------
    {
        "key": "cholesterol_total", "test_name": "Total Cholesterol", "aliases": ["total cholesterol", "cholesterol total", "cholesterol"],
        "low": 0.0, "high": 200.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Desirable total cholesterol is below 200 mg/dL.",
        "source": "AHA / NCEP ATP III Guidelines",
    },
    {
        "key": "ldl", "test_name": "LDL Cholesterol", "aliases": ["ldl", "ldl cholesterol"],
        "low": 0.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Optimal general target is below 100 mg/dL; individual targets vary by risk.",
        "source": "AHA / NCEP ATP III Guidelines",
    },
    {
        "key": "hdl_male", "test_name": "HDL Cholesterol", "aliases": ["hdl", "hdl cholesterol"],
        "low": 40.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "male",
        "notes": "Higher HDL is generally desirable (≥ 40 mg/dL in men).",
        "source": "AHA / NCEP ATP III Guidelines",
    },
    {
        "key": "hdl_female", "test_name": "HDL Cholesterol", "aliases": ["hdl", "hdl cholesterol"],
        "low": 50.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "female",
        "notes": "Higher HDL is generally desirable (≥ 50 mg/dL in women).",
        "source": "AHA / NCEP ATP III Guidelines",
    },
    {
        "key": "triglycerides", "test_name": "Triglycerides", "aliases": ["triglycerides", "triglyceride", "tg"],
        "low": 0.0, "high": 150.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Normal fasting triglycerides are below 150 mg/dL.",
        "source": "AHA / NCEP ATP III Guidelines",
    },

    # ---------- 5. Thyroid Function ----------
    {
        "key": "tsh", "test_name": "TSH", "aliases": ["tsh", "thyroid stimulating hormone"],
        "low": 0.4, "high": 4.0, "unit": "uIU/mL", "age_group": "adult", "sex": "all",
        "notes": "Non-pregnant adult reference interval; assay-dependent.",
        "source": "American Thyroid Association / MedlinePlus",
    },
    {
        "key": "free_t4", "test_name": "Free T4", "aliases": ["free t4", "ft4"],
        "low": 0.8, "high": 1.8, "unit": "ng/dL", "age_group": "adult", "sex": "all",
        "notes": "Assay-dependent; confirm with lab reference.",
        "source": "Mayo Clinic Laboratories / MedlinePlus",
    },

    # ---------- 6. Blood Glucose ----------
    {
        "key": "fasting_glucose", "test_name": "Fasting Blood Glucose", "aliases": ["fasting glucose", "fasting blood sugar", "fbs", "fpg"],
        "low": 70.0, "high": 99.0, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Normal fasting plasma glucose (8+ hours fasting).",
        "source": "American Diabetes Association (ADA)",
    },
    {
        "key": "hba1c", "test_name": "HbA1c", "aliases": ["hba1c", "a1c", "glycated hemoglobin", "glycosylated hemoglobin"],
        "low": 4.0, "high": 5.6, "unit": "%", "age_group": "adult", "sex": "all",
        "notes": "Non-diabetic adult reference range (< 5.7%).",
        "source": "American Diabetes Association (ADA)",
    },

    # ---------- 7. Electrolytes ----------
    {
        "key": "sodium", "test_name": "Sodium", "aliases": ["sodium", "serum sodium", "na"],
        "low": 135.0, "high": 145.0, "unit": "mEq/L", "age_group": "adult", "sex": "all",
        "notes": "Standard adult serum sodium interval.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "potassium", "test_name": "Potassium", "aliases": ["potassium", "serum potassium", "k+"],
        "low": 3.5, "high": 5.0, "unit": "mEq/L", "age_group": "adult", "sex": "all",
        "notes": "Standard adult serum potassium interval.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },
    {
        "key": "chloride", "test_name": "Chloride", "aliases": ["chloride", "serum chloride", "cl"],
        "low": 96.0, "high": 106.0, "unit": "mEq/L", "age_group": "adult", "sex": "all",
        "notes": "Standard adult serum chloride interval.",
        "source": "MedlinePlus Lab Tests Information",
    },
    {
        "key": "calcium", "test_name": "Calcium", "aliases": ["calcium", "serum calcium"],
        "low": 8.5, "high": 10.5, "unit": "mg/dL", "age_group": "adult", "sex": "all",
        "notes": "Total serum calcium interval.",
        "source": "MedlinePlus Lab Tests Information",
    },

    # ---------- 8. Vitamins & Minerals ----------
    {
        "key": "vitamin_d", "test_name": "Vitamin D (25-OH)", "aliases": ["vitamin d", "25-oh vitamin d", "25 hydroxy vitamin d"],
        "low": 30.0, "high": 100.0, "unit": "ng/mL", "age_group": "adult", "sex": "all",
        "notes": "Common lab sufficiency range; clinical cutoffs vary by guideline.",
        "source": "Endocrine Society / MedlinePlus",
    },
    {
        "key": "vitamin_b12", "test_name": "Vitamin B12", "aliases": ["vitamin b12", "b12", "cobalamin"],
        "low": 200.0, "high": 900.0, "unit": "pg/mL", "age_group": "adult", "sex": "all",
        "notes": "Standard adult serum B12 interval.",
        "source": "MedlinePlus / Mayo Clinic Laboratories",
    },

    # ---------- 9. Urine Analysis ----------
    {
        "key": "urine_ph", "test_name": "Urine pH", "aliases": ["urine ph"],
        "low": 4.5, "high": 8.0, "unit": "pH", "age_group": "adult", "sex": "all",
        "notes": "Normal random urine pH range.",
        "source": "MedlinePlus Urinalysis Reference",
    },
    {
        "key": "urine_sg", "test_name": "Urine Specific Gravity", "aliases": ["specific gravity", "urine specific gravity"],
        "low": 1.005, "high": 1.030, "unit": "sg", "age_group": "adult", "sex": "all",
        "notes": "Reflects urine concentration.",
        "source": "MedlinePlus Urinalysis Reference",
    },
]


def _norm_name(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\.\-/ ]", " ", (text or "").lower())).strip()


def _norm_unit(unit: str | None) -> str:
    return re.sub(r"\s+", "", (unit or "").lower()).replace("×", "x").replace("μ", "u").replace("µ", "u")


def _units_compatible(provided_unit: str | None, db_unit: str) -> bool:
    p = _norm_unit(provided_unit)
    allowed = UNIT_FAMILIES.get(db_unit, {_norm_unit(db_unit)})
    return p in allowed


def lookup_fallback_reference_range(
    test_name: str,
    unit: str | None,
    patient_age: int | None = None,
    patient_sex: str | None = None,
) -> dict | None:
    """Return an applicable adult reference range ONLY when name, unit, age & sex match safely."""
    # Do not apply adult ranges to children (< 18 years)
    if patient_age is not None and patient_age < 18:
        return None

    name_norm = _norm_name(test_name)
    if not name_norm:
        return None

    sex_norm = (patient_sex or "").strip().lower()
    if sex_norm in ("m", "male"):
        sex_norm = "male"
    elif sex_norm in ("f", "female"):
        sex_norm = "female"
    else:
        sex_norm = ""

    for entry in REFERENCE_RANGES:
        matched_alias = False
        for alias in entry["aliases"]:
            if len(alias) <= 3:
                if re.search(rf"\b{re.escape(alias)}\b", name_norm):
                    matched_alias = True
                    break
            elif alias in name_norm:
                matched_alias = True
                break
        if not matched_alias:
            continue

        # Check sex applicability (never guess male vs female!)
        if entry["sex"] != "all":
            if not sex_norm or entry["sex"] != sex_norm:
                continue

        # Check strict unit compatibility
        if not _units_compatible(unit, entry["unit"]):
            continue

        return {
            "ref_low": entry["low"],
            "ref_high": entry["high"],
            "ref_text": f"{entry['low']:g} – {entry['high']:g}",
            "unit": entry["unit"],
            "source": entry["source"],
            "notes": entry["notes"],
            "age_group": entry["age_group"],
            "sex": entry["sex"],
        }

    return None
