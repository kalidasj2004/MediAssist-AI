"""Comprehensive, cited local clinical reference range database.

Used ONLY as a transparent, clearly labeled fallback when a laboratory report
does NOT print a reference range for a test. Never overrides a valid range
extracted from the uploaded report, never applies adult ranges to children (< 18),
never guesses male vs. female for sex-specific tests, and never compares
incompatible units without an explicit, scientifically valid conversion.

Sources (standard public medical references):
- MedlinePlus Medical Encyclopedia (https://medlineplus.gov/lab-tests/)
- Mayo Clinic Laboratories (https://www.mayocliniclabs.com/test-catalog)
- American Diabetes Association (https://diabetes.org/)
- American Heart Association (https://www.heart.org/)
- American Thyroid Association (https://www.thyroid.org/)
- National Kidney Foundation (https://www.kidney.org/)
- Endocrine Society (https://www.endocrine.org/)
- WHO Hematology Guidelines (https://www.who.int/)
"""

from __future__ import annotations

import re

UNIT_FAMILIES: dict[str, set[str]] = {
    "g/dL": {"g/dl", "gm/dl", "g%", "gm%"},
    "%": {"%", "percent"},
    "fL": {"fl"},
    "pg": {"pg"},
    "mg/dL": {"mg/dl"},
    "mg/L": {"mg/l"},
    "U/L": {"u/l", "iu/l"},
    "mEq/L": {"meq/l", "mmol/l"},
    "uIU/mL": {"uiu/ml", "miu/l", "µiu/ml", "μiu/ml"},
    "ng/dL": {"ng/dl"},
    "ng/mL": {"ng/ml"},
    "pg/mL": {"pg/ml"},
    "ug/dL": {"ug/dl", "mcg/dl", "µg/dl", "μg/dl"},
    "g/L": {"g/l"},
    "mm/hr": {"mm/hr", "mm/h"},
    "10^3/uL": {
        "x10^3/ul", "10^3/ul", "10³/µl", "10³/ul", "10⁹/µl", "10⁹/ul", "10^9/l",
        "x1043/pl", "x1043/ul", "10^3/pl", "k/ul", "thousand/ul",
    },
    "/cmm": {"/cmm", "/cumm", "/ul", "/µl", "/μl", "cells/ul", "cells/cumm", "/mm3", "/mm³"},
    "10^6/uL": {"x10^6/ul", "10^6/ul", "mill/cumm", "million/cumm", "mill/cmm", "million/cmm", "mill/ul", "m/ul"},
    "sg": {"sg", "specificgravity", ""},
    "pH": {"ph", ""},
}

# Exact, scientifically valid unit conversion factors (from_family -> to_family -> factor)
UNIT_CONVERSIONS: dict[tuple[str, str], float] = {
    ("10^3/uL", "/cmm"): 1000.0,
    ("/cmm", "10^3/uL"): 0.001,
    ("g/dL", "g/L"): 10.0,
    ("g/L", "g/dL"): 0.1,
    ("mg/dL", "mg/L"): 10.0,
    ("mg/L", "mg/dL"): 0.1,
}

URL_MEDLINEPLUS = "https://medlineplus.gov/lab-tests/"
URL_MAYO = "https://www.mayocliniclabs.com/test-catalog"
URL_ADA = "https://diabetes.org/about-diabetes/diagnosis"
URL_AHA = "https://www.heart.org/en/health-topics/cholesterol"
URL_ATA = "https://www.thyroid.org/thyroid-function-tests/"
URL_NKF = "https://www.kidney.org/atoz/content/about-chronic-kidney-disease"
URL_ENDOCRINE = "https://www.endocrine.org/"
URL_WHO = "https://www.who.int/"

REFERENCE_RANGES: list[dict] = [
    # ---------- 1. Complete Blood Count (CBC) ----------
    {"key": "hemoglobin_male", "test_name": "Haemoglobin", "aliases": ["haemoglobin", "hemoglobin", "hgb", "hb"], "low": 13.0, "high": 17.0, "unit": "g/dL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male reference interval.", "source": "WHO / MedlinePlus Hematology Reference", "source_url": URL_WHO},
    {"key": "hemoglobin_female", "test_name": "Haemoglobin", "aliases": ["haemoglobin", "hemoglobin", "hgb", "hb"], "low": 12.0, "high": 15.5, "unit": "g/dL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult non-pregnant female reference interval.", "source": "WHO / MedlinePlus Hematology Reference", "source_url": URL_WHO},
    {"key": "rbc_male", "test_name": "RBC Count", "aliases": ["rbc", "total erythrocyte count", "erythrocyte count", "red blood cell"], "low": 4.5, "high": 5.5, "unit": "10^6/uL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male RBC reference interval.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "rbc_female", "test_name": "RBC Count", "aliases": ["rbc", "total erythrocyte count", "erythrocyte count", "red blood cell"], "low": 3.8, "high": 4.8, "unit": "10^6/uL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female RBC reference interval.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "wbc", "test_name": "Total Leucocyte Count (WBC)", "aliases": ["total leucocyte count", "total leukocyte count", "total count", "wbc", "tlc", "white blood cell"], "low": 4.0, "high": 10.0, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult WBC count (4.0–10.0 × 10³/µL or 4,000–10,000 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "pcv_male", "test_name": "PCV / Hematocrit", "aliases": ["pcv", "p.cv", "hematocrit", "haematocrit", "hct"], "low": 40.0, "high": 50.0, "unit": "%", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male packed cell volume.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "pcv_female", "test_name": "PCV / Hematocrit", "aliases": ["pcv", "p.cv", "hematocrit", "haematocrit", "hct"], "low": 36.0, "high": 46.0, "unit": "%", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female packed cell volume.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "esr_male", "test_name": "ESR", "aliases": ["esr", "erythrocyte sedimentation rate"], "low": 0.0, "high": 15.0, "unit": "mm/hr", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male (age < 50 typical cutoff).", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "esr_female", "test_name": "ESR", "aliases": ["esr", "erythrocyte sedimentation rate"], "low": 0.0, "high": 20.0, "unit": "mm/hr", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female (age < 50 typical cutoff).", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "retic", "test_name": "Reticulocyte Count", "aliases": ["reticulocyte count", "reticulocyte"], "low": 0.5, "high": 2.5, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of immature red blood cells.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 2. Red Blood Cell Indices ----------
    {"key": "mcv", "test_name": "MCV", "aliases": ["mcv", "m.c.v", "mean corpuscular volume"], "low": 80.0, "high": 100.0, "unit": "fL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Average red blood cell volume.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "mch", "test_name": "MCH", "aliases": ["mch", "m.c.h", "mean corpuscular hemoglobin"], "low": 27.0, "high": 32.0, "unit": "pg", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Average haemoglobin mass per red blood cell.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "mchc", "test_name": "MCHC", "aliases": ["mchc", "m.c.h.c", "mean corpuscular hemoglobin concentration"], "low": 32.0, "high": 36.0, "unit": "g/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Average haemoglobin concentration in packed red cells.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "rdw_sd", "test_name": "RDW-SD", "aliases": ["rdw-sd", "rdw sd"], "low": 35.0, "high": 56.0, "unit": "fL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard deviation of red cell distribution width; analyzer-specific.", "source": "Standard Automated Hematology Analyzer Reference", "source_url": URL_MAYO},
    {"key": "rdw_cv", "test_name": "RDW-CV", "aliases": ["rdw", "rdw-cv", "r.d.w. cv", "red cell distribution width"], "low": 11.5, "high": 14.5, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Measures variation in red blood cell size.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},

    # ---------- 3. Platelet Profile ----------
    {"key": "platelets", "test_name": "Platelet Count", "aliases": ["platelet count", "platelets", "plt"], "low": 150.0, "high": 410.0, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult platelet count (150–410 × 10³/µL or 150,000–410,000 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "mpv", "test_name": "MPV", "aliases": ["mpv", "mean platelet volume"], "low": 7.5, "high": 11.5, "unit": "fL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Average platelet volume; analyzer-specific.", "source": "Standard Clinical Hematology Reference", "source_url": URL_MEDLINEPLUS},
    {"key": "pct", "test_name": "Plateletcrit (PCT)", "aliases": ["pct", "plateletcrit"], "low": 0.17, "high": 0.35, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Volume percentage of platelets; analyzer-specific.", "source": "Standard Automated Hematology Analyzer Reference", "source_url": URL_MAYO},
    {"key": "pdw", "test_name": "PDW", "aliases": ["pdw", "platelet distribution width"], "low": 9.0, "high": 17.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Variation in platelet size in %; fL scales vary by analyzer.", "source": "Standard Automated Hematology Analyzer Reference", "source_url": URL_MAYO},

    # ---------- 4. Differential WBC Count (%) ----------
    {"key": "neutrophils_pct", "test_name": "Neutrophils", "aliases": ["neutrophils", "neutrophil", "neut", "polymorphs"], "low": 40.0, "high": 70.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of neutrophils in differential WBC count.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "lymphocytes_pct", "test_name": "Lymphocytes", "aliases": ["lymphocytes", "lymphocyte", "lymph"], "low": 20.0, "high": 40.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of lymphocytes in differential WBC count.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "monocytes_pct", "test_name": "Monocytes", "aliases": ["monocytes", "monocyte"], "low": 2.0, "high": 8.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of monocytes in differential WBC count.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "eosinophils_pct", "test_name": "Eosinophils", "aliases": ["eosinophils", "eosinophil"], "low": 1.0, "high": 6.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of eosinophils in differential WBC count.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "basophils_pct", "test_name": "Basophils", "aliases": ["basophils", "basophil"], "low": 0.0, "high": 1.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of basophils in differential WBC count.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 5. Absolute Differential WBC Count (auto-converts 10^3/uL <-> /cmm) ----------
    {"key": "neutrophils_abs", "test_name": "Absolute Neutrophil Count (ANC)", "aliases": ["neutrophils", "neutrophil", "neut", "anc", "absolute neutrophil"], "low": 1.5, "high": 7.5, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": True, "notes": "Adult absolute neutrophil count (1.5–7.5 × 10³/µL = 1,500–7,500 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "lymphocytes_abs", "test_name": "Absolute Lymphocyte Count (ALC)", "aliases": ["lymphocytes", "lymphocyte", "lymph", "alc", "absolute lymphocyte"], "low": 1.0, "high": 4.0, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": True, "notes": "Adult absolute lymphocyte count (1.0–4.0 × 10³/µL = 1,000–4,000 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "monocytes_abs", "test_name": "Absolute Monocyte Count (AMC)", "aliases": ["monocytes", "monocyte", "amc", "absolute monocyte"], "low": 0.2, "high": 0.8, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": True, "notes": "Adult absolute monocyte count (0.2–0.8 × 10³/µL = 200–800 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "eosinophils_abs", "test_name": "Absolute Eosinophil Count (AEC)", "aliases": ["eosinophils", "eosinophil", "aec", "absolute eosinophil"], "low": 0.02, "high": 0.5, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": True, "notes": "Adult absolute eosinophil count (0.02–0.5 × 10³/µL = 20–500 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "basophils_abs", "test_name": "Absolute Basophil Count (ABC)", "aliases": ["basophils", "basophil", "abc", "absolute basophil"], "low": 0.0, "high": 0.1, "unit": "10^3/uL", "age_group": "adult", "sex": "all", "is_abs": True, "notes": "Adult absolute basophil count (0.0–0.1 × 10³/µL = 0–100 /cmm).", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},

    # ---------- 6. Liver Function Tests (LFT) ----------
    {"key": "alt", "test_name": "ALT (SGPT)", "aliases": ["alt", "sgpt", "alanine aminotransferase"], "low": 7.0, "high": 56.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Ranges vary slightly by lab and sex.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "ast", "test_name": "AST (SGOT)", "aliases": ["ast", "sgot", "aspartate aminotransferase"], "low": 10.0, "high": 40.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Ranges vary slightly by laboratory.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "alp", "test_name": "Alkaline Phosphatase (ALP)", "aliases": ["alp", "alkaline phosphatase"], "low": 44.0, "high": 147.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Physiologically higher in growing children.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "ggt_male", "test_name": "GGT", "aliases": ["ggt", "gamma gt", "gamma-glutamyl transferase"], "low": 8.0, "high": 61.0, "unit": "U/L", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male GGT reference interval.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "ggt_female", "test_name": "GGT", "aliases": ["ggt", "gamma gt", "gamma-glutamyl transferase"], "low": 5.0, "high": 36.0, "unit": "U/L", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female GGT reference interval.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "bilirubin_direct", "test_name": "Direct Bilirubin", "aliases": ["direct bilirubin", "conjugated bilirubin"], "low": 0.0, "high": 0.3, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Adult direct (conjugated) bilirubin.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "bilirubin_indirect", "test_name": "Indirect Bilirubin", "aliases": ["indirect bilirubin", "unconjugated bilirubin"], "low": 0.1, "high": 0.9, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Calculated unconjugated bilirubin.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "bilirubin_total", "test_name": "Total Bilirubin", "aliases": ["total bilirubin", "bilirubin total", "bilirubin"], "low": 0.1, "high": 1.2, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult total bilirubin interval.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "albumin", "test_name": "Albumin", "aliases": ["albumin", "serum albumin"], "low": 3.4, "high": 5.4, "unit": "g/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Main protein synthesized by the liver.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "total_protein", "test_name": "Total Protein", "aliases": ["total protein", "serum total protein"], "low": 6.0, "high": 8.3, "unit": "g/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Combined albumin and globulin.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "globulin", "test_name": "Globulin", "aliases": ["globulin", "serum globulin"], "low": 2.0, "high": 3.5, "unit": "g/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum globulin interval.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 7. Kidney Function Tests (KFT) ----------
    {"key": "creatinine_male", "test_name": "Creatinine", "aliases": ["creatinine", "serum creatinine"], "low": 0.7, "high": 1.3, "unit": "mg/dL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male serum creatinine.", "source": "National Kidney Foundation / MedlinePlus", "source_url": URL_NKF},
    {"key": "creatinine_female", "test_name": "Creatinine", "aliases": ["creatinine", "serum creatinine"], "low": 0.6, "high": 1.1, "unit": "mg/dL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female serum creatinine.", "source": "National Kidney Foundation / MedlinePlus", "source_url": URL_NKF},
    {"key": "urea", "test_name": "Blood Urea", "aliases": ["urea", "blood urea"], "low": 15.0, "high": 40.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Adult serum urea (distinct from BUN).", "source": "Standard Clinical Biochemistry Reference", "source_url": URL_NKF},
    {"key": "bun", "test_name": "BUN", "aliases": ["bun", "blood urea nitrogen"], "low": 7.0, "high": 20.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Blood Urea Nitrogen.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "uric_acid_male", "test_name": "Uric Acid", "aliases": ["uric acid", "serum uric acid"], "low": 3.5, "high": 7.2, "unit": "mg/dL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male reference interval.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "uric_acid_female", "test_name": "Uric Acid", "aliases": ["uric acid", "serum uric acid"], "low": 2.6, "high": 6.0, "unit": "mg/dL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female reference interval.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 8. Lipid Profile ----------
    {"key": "cholesterol_total", "test_name": "Total Cholesterol", "aliases": ["total cholesterol", "cholesterol total", "cholesterol"], "low": 0.0, "high": 200.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Desirable total cholesterol is below 200 mg/dL.", "source": "AHA / NCEP ATP III Guidelines", "source_url": URL_AHA},
    {"key": "ldl", "test_name": "LDL Cholesterol", "aliases": ["ldl", "ldl cholesterol"], "low": 0.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Optimal general target < 100 mg/dL.", "source": "AHA / NCEP ATP III Guidelines", "source_url": URL_AHA},
    {"key": "vldl", "test_name": "VLDL Cholesterol", "aliases": ["vldl", "vldl cholesterol"], "low": 5.0, "high": 40.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Typical adult fasting VLDL range.", "source": "MedlinePlus / AHA", "source_url": URL_AHA},
    {"key": "hdl_male", "test_name": "HDL Cholesterol", "aliases": ["hdl", "hdl cholesterol"], "low": 40.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Desirable ≥ 40 mg/dL in men.", "source": "AHA / NCEP ATP III Guidelines", "source_url": URL_AHA},
    {"key": "hdl_female", "test_name": "HDL Cholesterol", "aliases": ["hdl", "hdl cholesterol"], "low": 50.0, "high": 100.0, "unit": "mg/dL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Desirable ≥ 50 mg/dL in women.", "source": "AHA / NCEP ATP III Guidelines", "source_url": URL_AHA},
    {"key": "triglycerides", "test_name": "Triglycerides", "aliases": ["triglycerides", "triglyceride", "tg"], "low": 0.0, "high": 150.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Normal fasting triglycerides < 150 mg/dL.", "source": "AHA / NCEP ATP III Guidelines", "source_url": URL_AHA},

    # ---------- 9. Thyroid Function ----------
    {"key": "tsh", "test_name": "TSH", "aliases": ["tsh", "thyroid stimulating hormone"], "low": 0.4, "high": 4.0, "unit": "uIU/mL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Non-pregnant adult TSH; assay-dependent.", "source": "American Thyroid Association", "source_url": URL_ATA},
    {"key": "free_t3", "test_name": "Free T3", "aliases": ["free t3", "ft3"], "low": 2.3, "high": 4.2, "unit": "pg/mL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Assay-dependent adult Free T3.", "source": "American Thyroid Association / Mayo", "source_url": URL_ATA},
    {"key": "free_t4", "test_name": "Free T4", "aliases": ["free t4", "ft4"], "low": 0.8, "high": 1.8, "unit": "ng/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Assay-dependent adult Free T4.", "source": "American Thyroid Association / Mayo", "source_url": URL_ATA},
    {"key": "total_t3", "test_name": "Total T3", "aliases": ["total t3", "t3"], "low": 80.0, "high": 200.0, "unit": "ng/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult Total T3.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "total_t4", "test_name": "Total T4", "aliases": ["total t4", "t4"], "low": 5.1, "high": 14.1, "unit": "ug/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult Total T4.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},

    # ---------- 10. Blood Glucose ----------
    {"key": "fasting_glucose", "test_name": "Fasting Blood Glucose", "aliases": ["fasting glucose", "fasting blood sugar", "fbs", "fpg"], "low": 70.0, "high": 99.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Normal fasting plasma glucose (8+ hours fasting).", "source": "American Diabetes Association (ADA)", "source_url": URL_ADA},
    {"key": "rbs_ppbs", "test_name": "Random / Post-Prandial Glucose", "aliases": ["random blood sugar", "rbs", "post prandial", "ppbs"], "low": 70.0, "high": 140.0, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Normal 2-hour post-meal glucose (< 140 mg/dL).", "source": "American Diabetes Association (ADA)", "source_url": URL_ADA},
    {"key": "hba1c", "test_name": "HbA1c", "aliases": ["hba1c", "a1c", "glycated hemoglobin", "glycosylated hemoglobin"], "low": 4.0, "high": 5.6, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Non-diabetic adult reference range (< 5.7%).", "source": "American Diabetes Association (ADA)", "source_url": URL_ADA},

    # ---------- 11. Electrolytes ----------
    {"key": "sodium", "test_name": "Sodium", "aliases": ["sodium", "serum sodium", "na"], "low": 135.0, "high": 145.0, "unit": "mEq/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum sodium.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "potassium", "test_name": "Potassium", "aliases": ["potassium", "serum potassium", "k+"], "low": 3.5, "high": 5.0, "unit": "mEq/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum potassium.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "chloride", "test_name": "Chloride", "aliases": ["chloride", "serum chloride", "cl"], "low": 96.0, "high": 106.0, "unit": "mEq/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum chloride.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "bicarbonate", "test_name": "Bicarbonate (HCO3)", "aliases": ["bicarbonate", "hco3"], "low": 22.0, "high": 29.0, "unit": "mEq/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum bicarbonate.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "calcium", "test_name": "Calcium", "aliases": ["calcium", "serum calcium"], "low": 8.5, "high": 10.5, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Total serum calcium.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "magnesium", "test_name": "Magnesium", "aliases": ["magnesium", "serum magnesium"], "low": 1.7, "high": 2.2, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum magnesium.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "phosphorus", "test_name": "Phosphorus", "aliases": ["phosphorus", "phosphate", "serum phosphorus"], "low": 2.5, "high": 4.5, "unit": "mg/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum phosphorus.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 12. Iron Profile ----------
    {"key": "iron_male", "test_name": "Serum Iron", "aliases": ["serum iron", "iron"], "low": 65.0, "high": 175.0, "unit": "ug/dL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male serum iron.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "iron_female", "test_name": "Serum Iron", "aliases": ["serum iron", "iron"], "low": 50.0, "high": 170.0, "unit": "ug/dL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female serum iron.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "ferritin_male", "test_name": "Ferritin", "aliases": ["ferritin", "serum ferritin"], "low": 24.0, "high": 336.0, "unit": "ng/mL", "age_group": "adult", "sex": "male", "is_abs": False, "notes": "Adult male iron storage marker.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "ferritin_female", "test_name": "Ferritin", "aliases": ["ferritin", "serum ferritin"], "low": 11.0, "high": 307.0, "unit": "ng/mL", "age_group": "adult", "sex": "female", "is_abs": False, "notes": "Adult female iron storage marker.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "tibc", "test_name": "TIBC", "aliases": ["tibc", "total iron binding capacity"], "low": 250.0, "high": 450.0, "unit": "ug/dL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Total iron-binding capacity.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "tsat", "test_name": "Transferrin Saturation", "aliases": ["transferrin saturation", "tsat"], "low": 20.0, "high": 50.0, "unit": "%", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Percentage of transferrin bound to iron.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},

    # ---------- 13. Vitamins ----------
    {"key": "vitamin_d", "test_name": "Vitamin D (25-OH)", "aliases": ["vitamin d", "25-oh vitamin d", "25 hydroxy vitamin d"], "low": 30.0, "high": 100.0, "unit": "ng/mL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Common lab sufficiency range; cutoffs vary by guideline.", "source": "Endocrine Society / MedlinePlus", "source_url": URL_ENDOCRINE},
    {"key": "vitamin_b12", "test_name": "Vitamin B12", "aliases": ["vitamin b12", "b12", "cobalamin"], "low": 200.0, "high": 900.0, "unit": "pg/mL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum B12.", "source": "Mayo Clinic Laboratories / MedlinePlus", "source_url": URL_MAYO},
    {"key": "folate", "test_name": "Folate (Folic Acid)", "aliases": ["folate", "folic acid", "vitamin b9"], "low": 3.0, "high": 17.0, "unit": "ng/mL", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum folate.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},

    # ---------- 14. Other Routine & Urine ----------
    {"key": "crp", "test_name": "C-Reactive Protein (CRP)", "aliases": ["crp", "c-reactive protein"], "low": 0.0, "high": 10.0, "unit": "mg/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "General inflammation screening cutoff.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "ldh", "test_name": "LDH", "aliases": ["ldh", "lactate dehydrogenase"], "low": 140.0, "high": 280.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum LDH.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "amylase", "test_name": "Amylase", "aliases": ["amylase", "serum amylase"], "low": 30.0, "high": 110.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum amylase.", "source": "MedlinePlus Lab Tests", "source_url": URL_MEDLINEPLUS},
    {"key": "lipase", "test_name": "Lipase", "aliases": ["lipase", "serum lipase"], "low": 13.0, "high": 60.0, "unit": "U/L", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Standard adult serum lipase.", "source": "Mayo Clinic Laboratories", "source_url": URL_MAYO},
    {"key": "urine_ph", "test_name": "Urine pH", "aliases": ["urine ph"], "low": 4.5, "high": 8.0, "unit": "pH", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Normal random urine pH range.", "source": "MedlinePlus Urinalysis Reference", "source_url": URL_MEDLINEPLUS},
    {"key": "urine_sg", "test_name": "Urine Specific Gravity", "aliases": ["specific gravity", "urine specific gravity"], "low": 1.005, "high": 1.030, "unit": "sg", "age_group": "adult", "sex": "all", "is_abs": False, "notes": "Reflects urine concentration.", "source": "MedlinePlus Urinalysis Reference", "source_url": URL_MEDLINEPLUS},
]


def _norm_name(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\.\-/ ]", " ", (text or "").lower())).strip()


def _norm_unit(unit: str | None) -> str:
    return re.sub(r"\s+", "", (unit or "").lower()).replace("×", "x").replace("μ", "u").replace("µ", "u")


def _find_unit_family(provided_unit: str | None) -> str | None:
    p = _norm_unit(provided_unit)
    for fam, aliases in UNIT_FAMILIES.items():
        if p in aliases:
            return fam
    return None


def _convert_range_for_unit(low: float, high: float, db_unit: str, provided_unit: str | None) -> tuple[float, float, str] | None:
    """Match unit family directly OR apply a scientifically valid conversion factor."""
    p_fam = _find_unit_family(provided_unit)
    if p_fam == db_unit:
        return low, high, db_unit
    if p_fam is not None and (db_unit, p_fam) in UNIT_CONVERSIONS:
        factor = UNIT_CONVERSIONS[(db_unit, p_fam)]
        return round(low * factor, 4), round(high * factor, 4), p_fam
    return None


def lookup_fallback_reference_range(
    test_name: str,
    unit: str | None,
    patient_age: int | None = None,
    patient_sex: str | None = None,
) -> dict | None:
    """Return an applicable adult reference range with optional valid unit conversion."""
    # Never apply adult ranges to pediatric patients (< 18 years)
    if patient_age is not None and patient_age < 18:
        return None

    name_norm = _norm_name(test_name)
    if not name_norm:
        return None

    query_is_abs = bool(re.search(r"\b(abs|absolute|anc|alc|amc|aec|abc)\b", name_norm))

    sex_norm = (patient_sex or "").strip().lower()
    if sex_norm in ("m", "male"):
        sex_norm = "male"
    elif sex_norm in ("f", "female"):
        sex_norm = "female"
    else:
        sex_norm = ""

    for entry in REFERENCE_RANGES:
        # Strictly prevent (Abs) rows from matching (%) rows and vice versa
        if bool(entry.get("is_abs")) != query_is_abs:
            continue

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

        # Never guess male vs female for sex-specific tests
        if entry["sex"] != "all":
            if not sex_norm or entry["sex"] != sex_norm:
                continue

        converted = _convert_range_for_unit(entry["low"], entry["high"], entry["unit"], unit)
        if converted is None:
            continue
        c_low, c_high, c_unit = converted

        return {
            "ref_low": c_low,
            "ref_high": c_high,
            "ref_text": f"{c_low:g} – {c_high:g}",
            "unit": c_unit,
            "source": entry["source"],
            "source_url": entry["source_url"],
            "notes": entry["notes"],
            "age_group": entry["age_group"],
            "sex": entry["sex"],
        }

    return None
