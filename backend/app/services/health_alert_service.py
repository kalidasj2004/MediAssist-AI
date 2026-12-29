"""Smart Health Alert & Safe Guidance engine for laboratory report evaluation.

Core safety rules enforced by design:
1. Never invent reference ranges. Missing/unparseable ranges or values return
   comparison_status='unable_to_determine' and alert_level='verification' (never 'normal').
2. Never mark a result 'critical' (RED) simply because it is outside the normal range.
   RED is triggered ONLY when a test matches a validated, unit-checked clinical critical
   threshold from established laboratory references.
3. Never diagnose a disease, recommend supplements/iron tablets, or alter medications.
4. Always provide traceable reference notes and distinguish educational guidance from
   professional medical advice.
"""

from __future__ import annotations

import re

from app.services.reference_ranges_db import lookup_fallback_reference_range

EDUCATIONAL_NOTE = (
    "Educational guidance only — not a diagnosis or treatment plan. "
    "Always discuss laboratory results with a qualified doctor who knows your "
    "full medical history, symptoms, and current medicines."
)

# Curated clinical guidance profiles for common laboratory tests.
# Critical thresholds are included ONLY for tests with widely validated clinical
# laboratory panic values (and only applied when the supplied unit matches unit_family).
LAB_GUIDANCE_PROFILES: list[dict] = [
    {
        "key": "glucose",
        "display_name": "Blood Glucose",
        "aliases": [
            "glucose", "fasting glucose", "fasting blood sugar", "fbs", "fpg",
            "blood sugar", "random blood sugar", "rbs", "post prandial", "ppbs",
        ],
        "unit_family": "mg/dL",
        "critical_low": 54.0,
        "critical_high": 400.0,
        "critical_source": "American Diabetes Association (ADA) / Standard Clinical Lab Critical Values.",
        "context_note": "Glucose interpretation strongly depends on whether the sample was taken fasting, after a meal (post-prandial), or randomly.",
        "requires_fasting_note": True,
        "what_it_measures": "Measures the amount of sugar (glucose) circulating in your blood, which is your body's primary source of energy.",
        "low_reasons": [
            "Long gaps between meals or intense physical activity without eating.",
            "In people taking insulin or certain diabetes medicines, an imbalance between dose, food, and activity.",
            "Less commonly, hormonal, liver, or other medical conditions evaluated by a doctor.",
        ],
        "high_reasons": [
            "The sample may not have been taken strictly fasting (recent food or sweet drink).",
            "Reduced insulin effectiveness (insulin resistance), prediabetes, or diabetes.",
            "Temporary stress, acute illness, or certain medicines such as corticosteroids.",
        ],
        "low_actions": [
            "Confirm whether you had symptoms such as shakiness, sweating, dizziness, or confusion.",
            "Do not adjust any prescribed diabetes medicine on your own; contact your doctor promptly.",
            "Ask your healthcare provider whether a repeat test or glucose monitoring plan is needed.",
        ],
        "high_actions": [
            "Focus on balanced meals rich in vegetables, whole grains, and fiber while limiting sugary drinks and refined carbohydrates.",
            "Maintain regular, suitable physical activity such as daily walking if approved by your doctor.",
            "Discuss the result with your doctor and ask whether a fasting repeat test or HbA1c test is appropriate.",
        ],
        "reference_source": "ADA Standards of Care / MedlinePlus Lab Tests Information.",
    },
    {
        "key": "hba1c",
        "display_name": "HbA1c",
        "aliases": ["hba1c", "a1c", "glycated hemoglobin", "glycosylated hemoglobin"],
        "unit_family": "%",
        "critical_low": None,
        "critical_high": None,
        "context_note": "HbA1c reflects average blood sugar over roughly 2–3 months and does not require fasting. Certain conditions affecting red blood cells (such as anemia) can affect accuracy.",
        "what_it_measures": "Shows the average level of sugar attached to red blood cells over approximately the past 2 to 3 months.",
        "low_reasons": [
            "Frequently low blood sugar episodes, or conditions that shorten red blood cell lifespan.",
            "Recent blood loss or certain types of anemia can make the reading appear lower.",
        ],
        "high_reasons": [
            "Consistently higher average blood sugar over recent months (possible prediabetes or diabetes).",
            "Changes in diet, activity, stress, illness, or adherence to prescribed management plans.",
        ],
        "low_actions": [
            "Review the reading with your doctor, especially alongside recent fasting glucose results.",
            "Ask whether conditions affecting red blood cells could influence the test result.",
        ],
        "high_actions": [
            "Adopt sustainable balanced eating habits (portion control, fiber-rich foods, fewer sugary beverages).",
            "Include regular physical activity suited to your fitness level after consulting your doctor.",
            "Schedule a routine consultation to discuss whether repeat testing or lifestyle/medical evaluation is needed.",
        ],
        "reference_source": "ADA Standards of Care / NHS A1c Guide.",
    },
    {
        "key": "haemoglobin",
        "display_name": "Haemoglobin",
        "aliases": ["haemoglobin", "hemoglobin", "hb", "hgb"],
        "unit_family": "g/dL",
        "critical_low": 7.0,
        "critical_high": 20.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds (WHO / College of American Pathologists).",
        "context_note": "Normal haemoglobin ranges differ significantly by age, biological sex, altitude, and pregnancy status. Always rely on the lab's specific reference range.",
        "requires_sex_note": True,
        "what_it_measures": "Measures the iron-rich protein inside red blood cells that carries oxygen from your lungs to the rest of your body.",
        "low_reasons": [
            "Nutritional deficiencies such as low iron, vitamin B12, or folate — the exact cause requires proper testing.",
            "Blood loss (for example, heavy menstrual periods or hidden digestive bleeding).",
            "Chronic inflammatory conditions, kidney disease, or inherited blood conditions.",
        ],
        "high_reasons": [
            "Dehydration (which temporarily concentrates the blood).",
            "Living at high altitude, smoking, or certain lung/heart conditions that lower oxygen levels.",
            "Less commonly, bone marrow conditions evaluated by a physician.",
        ],
        "low_actions": [
            "Low haemoglobin has several different causes — do NOT start iron tablets or supplements without a doctor confirming the exact cause.",
            "Ask your doctor whether follow-up tests (such as iron studies, ferritin, vitamin B12, or blood smear) are needed.",
            "Maintain a balanced diet; specific dietary advice depends on the confirmed cause.",
        ],
        "high_actions": [
            "Stay adequately hydrated with plain water and discuss the result with your doctor.",
            "Ask whether a repeat complete blood count (CBC) or further evaluation is recommended.",
        ],
        "reference_source": "WHO Haemoglobin Guidelines / MedlinePlus Complete Blood Count.",
    },
    {
        "key": "wbc",
        "display_name": "WBC (Total Leucocyte Count)",
        "aliases": ["wbc", "total leucocyte count", "tlc", "white blood cell", "leukocyte"],
        "unit_family": "/cumm",
        "critical_low": 2000.0,
        "critical_high": 30000.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds.",
        "context_note": "Unit differences matter greatly (some labs report in 10^3/µL instead of /cumm). Verify the printed unit carefully.",
        "what_it_measures": "Counts white blood cells, which are your body's primary immune defense against infections.",
        "low_reasons": [
            "Recent viral infections temporarily lowering immune cell counts.",
            "Certain medications, nutritional deficiencies, or bone marrow conditions.",
        ],
        "high_reasons": [
            "Active infection (bacterial or other) or general inflammation.",
            "Physical stress, smoking, allergic reactions, or certain medicines like steroids.",
        ],
        "low_actions": [
            "Discuss the result with your doctor and mention any recent fever, fatigue, or medications.",
            "Ask whether a repeat CBC or differential count is advisable.",
        ],
        "high_actions": [
            "Share any symptoms such as fever, cough, pain, or recent infection with your doctor.",
            "Avoid self-medicating with antibiotics; let a physician interpret whether infection is present.",
        ],
        "reference_source": "MedlinePlus WBC Count / NHS Blood Tests Guide.",
    },
    {
        "key": "platelets",
        "display_name": "Platelet Count",
        "aliases": ["platelet", "platelets", "plt", "thrombocyte"],
        "unit_family": "/cumm",
        "critical_low": 50000.0,
        "critical_high": 1000000.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds.",
        "context_note": "Some labs express platelets in lakhs/µL or 10^3/µL rather than full counts per cubic mm. Double-check the unit on your report.",
        "what_it_measures": "Counts tiny blood cell fragments that help your blood clot and stop bleeding after an injury.",
        "low_reasons": [
            "Viral illnesses (such as dengue or other viral fevers) temporarily reducing platelets.",
            "Certain medications, vitamin deficiencies, or liver/immune conditions.",
            "Occasional harmless lab clumping error (verified by repeat testing or blood smear).",
        ],
        "high_reasons": [
            "Recovery phase from infection, inflammation, or iron deficiency.",
            "Less commonly, bone marrow disorders assessed by a physician.",
        ],
        "low_actions": [
            "Seek prompt medical review if accompanied by fever, unexplained bruising, gum bleeding, or tiny red skin spots.",
            "Avoid taking pain relievers like aspirin or NSAIDs without a doctor's approval.",
        ],
        "high_actions": [
            "Consult your doctor to check whether inflammation, iron deficiency, or a repeat test explains the reading.",
        ],
        "reference_source": "MedlinePlus Platelet Count / Standard Lab References.",
    },
    {
        "key": "total_cholesterol",
        "display_name": "Total Cholesterol",
        "aliases": ["total cholesterol", "cholesterol total", "serum cholesterol", "cholesterol"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Total cholesterol is best interpreted alongside HDL, LDL, triglycerides, age, blood pressure, and overall heart risk — never in isolation.",
        "what_it_measures": "Measures the combined total of cholesterol (HDL, LDL, and part of triglycerides) circulating in your blood.",
        "low_reasons": [
            "Often seen naturally with low-fat diets, hyperthyroidism, malabsorption, or certain medicines.",
        ],
        "high_reasons": [
            "Diet high in saturated or trans fats, low physical activity, or family genetics.",
            "Conditions such as diabetes, hypothyroidism, or kidney disorders.",
        ],
        "low_actions": [
            "Discuss with your doctor if the result is unexpectedly low or accompanied by weight loss or fatigue.",
        ],
        "high_actions": [
            "Emphasize heart-healthy eating: more vegetables, oats, legumes, nuts, and whole grains; fewer fried and ultra-processed foods.",
            "Aim for regular moderate physical activity (such as brisk walking) as appropriate for your health.",
            "Review the complete lipid profile (LDL, HDL, triglycerides) with your doctor.",
        ],
        "reference_source": "American Heart Association (AHA) / MedlinePlus Lipid Panel.",
    },
    {
        "key": "ldl",
        "display_name": "LDL Cholesterol",
        "aliases": ["ldl", "ldl cholesterol", "ldl-c", "low density lipoprotein"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Target LDL levels vary depending on a person's overall cardiovascular risk, age, and medical history.",
        "what_it_measures": "Measures low-density lipoprotein cholesterol (often called 'bad' cholesterol), which can build up inside artery walls over time.",
        "low_reasons": [
            "Usually desirable, especially for people managing heart risk under medical care.",
        ],
        "high_reasons": [
            "Saturated/trans fats in the diet, sedentary habits, excess body weight, or genetic predisposition.",
            "Other health factors such as underactive thyroid or diabetes.",
        ],
        "low_actions": [
            "Continue following your doctor's regular check-up schedule.",
        ],
        "high_actions": [
            "Limit saturated fats (heavy butter, ghee in excess, fatty meats, bakery pastries) and increase soluble fiber (oats, beans, fruits).",
            "Maintain consistent physical activity and healthy sleep habits.",
            "Consult your doctor about your overall heart risk before considering any treatment.",
        ],
        "reference_source": "American Heart Association (AHA) / NHS High Cholesterol Guide.",
    },
    {
        "key": "hdl",
        "display_name": "HDL Cholesterol",
        "aliases": ["hdl", "hdl cholesterol", "hdl-c", "high density lipoprotein"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Reference thresholds for HDL can differ slightly between men and women.",
        "requires_sex_note": True,
        "what_it_measures": "Measures high-density lipoprotein ('good') cholesterol, which helps transport excess cholesterol back to the liver.",
        "low_reasons": [
            "Low physical activity, smoking, insulin resistance, or elevated triglycerides.",
        ],
        "high_reasons": [
            "Higher HDL is generally considered favorable for heart health, though very high values may be reviewed in full clinical context.",
        ],
        "low_actions": [
            "Regular aerobic exercise and avoiding tobacco use are well-known ways to support healthier HDL levels.",
            "Include healthy unsaturated fats (nuts, seeds, olive/mustard oil in moderation) within a balanced diet.",
            "Discuss the full lipid profile with your doctor.",
        ],
        "high_actions": [
            "Mention the result at your routine check-up so your doctor can view it alongside LDL and triglycerides.",
        ],
        "reference_source": "American Heart Association (AHA) / MedlinePlus.",
    },
    {
        "key": "triglycerides",
        "display_name": "Triglycerides",
        "aliases": ["triglycerides", "triglyceride", "tg", "tgl"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Triglycerides are strongly affected by recent meals and alcohol. Confirm whether the blood test was taken fasting (typically 9–12 hours).",
        "requires_fasting_note": True,
        "what_it_measures": "Measures a type of blood fat that stores unused calories from food for future energy.",
        "low_reasons": [
            "Generally seen with very low-fat diets, malnutrition, or hyperthyroidism.",
        ],
        "high_reasons": [
            "High intake of refined sugars, refined carbohydrates, sugary drinks, or alcohol.",
            "Testing without fasting, excess weight, diabetes, or underactive thyroid.",
        ],
        "low_actions": [
            "If unexpectedly low with fatigue or weight change, mention it to your doctor.",
        ],
        "high_actions": [
            "Cut back on sugary drinks, sweets, white bread/refined carbs, and alcohol.",
            "Stay physically active and ask your doctor whether a repeat fasting lipid profile is appropriate.",
        ],
        "reference_source": "American Heart Association (AHA) / MedlinePlus.",
    },
    {
        "key": "creatinine",
        "display_name": "Serum Creatinine",
        "aliases": ["creatinine", "serum creatinine", "s. creatinine", "s creatinine"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": 4.0,
        "critical_source": "Standard Clinical Laboratory Critical Value References (elevated acute kidney injury alert).",
        "context_note": "Creatinine depends on age, biological sex, muscle mass, and hydration. Doctors commonly interpret it alongside eGFR and urine tests.",
        "requires_sex_note": True,
        "what_it_measures": "Measures a normal waste product from muscle breakdown that healthy kidneys filter out of the blood.",
        "low_reasons": [
            "Lower muscle mass (older age, smaller body build) or occasionally pregnancy.",
        ],
        "high_reasons": [
            "Temporary dehydration or heavy exercise prior to testing.",
            "Reduced kidney filtering function from various acute or chronic causes.",
            "Certain medicines (such as NSAID pain relievers) affecting kidney blood flow.",
        ],
        "low_actions": [
            "Usually benign when mildly low, but confirm with your doctor at a routine visit.",
        ],
        "high_actions": [
            "Arrange a professional medical assessment to evaluate kidney function (often with eGFR and urine testing).",
            "Avoid self-medication — especially over-the-counter NSAID painkillers (like ibuprofen or diclofenac) — without your doctor's approval.",
            "Do not make drastic dietary protein or fluid changes without medical guidance.",
        ],
        "reference_source": "KDIGO Kidney Guidelines / MedlinePlus Creatinine Test.",
    },
    {
        "key": "urea",
        "display_name": "Blood Urea / BUN",
        "aliases": ["urea", "blood urea", "bun", "blood urea nitrogen", "serum urea"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Urea and BUN are related but use different numerical ranges — always check which one your lab printed.",
        "what_it_measures": "Measures nitrogen waste produced when the liver breaks down protein, cleared from blood by the kidneys.",
        "low_reasons": [
            "Low protein intake, overhydration, or liver conditions.",
        ],
        "high_reasons": [
            "Dehydration, high-protein diet, or reduced kidney clearance.",
            "Acute illness, stress, or certain medications such as corticosteroids.",
        ],
        "low_actions": [
            "Mention at your routine check-up so your doctor can view it with liver and nutritional markers.",
        ],
        "high_actions": [
            "Avoid self-medicating with painkillers and discuss the result with your doctor alongside serum creatinine.",
        ],
        "reference_source": "MedlinePlus BUN Test / NHS Kidney Function Tests.",
    },
    {
        "key": "sodium",
        "display_name": "Serum Sodium",
        "aliases": ["sodium", "serum sodium", "na", "na+"],
        "unit_family": "mEq/L",
        "critical_low": 120.0,
        "critical_high": 160.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds.",
        "context_note": "Sodium balances water inside and outside your cells and is sensitive to hydration, diuretics, and illness.",
        "what_it_measures": "Measures the sodium electrolyte level that regulates body fluid balance, nerve signals, and muscle function.",
        "low_reasons": [
            "Excess water retention, vomiting/diarrhea, or certain medicines (like diuretics).",
            "Heart, kidney, liver, or hormonal conditions evaluated by a physician.",
        ],
        "high_reasons": [
            "Dehydration from inadequate fluid intake, fever, sweating, or fluid loss.",
        ],
        "low_actions": [
            "Seek prompt advice if accompanied by confusion, severe headache, nausea, or weakness.",
            "Do not alter fluid intake drastically or stop prescribed diuretics without medical guidance.",
        ],
        "high_actions": [
            "Review fluid intake with a doctor promptly, especially if feeling very thirsty, weak, or drowsy.",
        ],
        "reference_source": "MedlinePlus Sodium Blood Test / Standard Lab References.",
    },
    {
        "key": "potassium",
        "display_name": "Serum Potassium",
        "aliases": ["potassium", "serum potassium", "k+", "k "],
        "unit_family": "mEq/L",
        "critical_low": 2.5,
        "critical_high": 6.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds.",
        "context_note": "Occasionally a blood draw sample breaks red blood cells (hemolysis), causing a falsely high potassium reading — doctors confirm abnormal results carefully.",
        "what_it_measures": "Measures the potassium electrolyte essential for normal heart rhythm, nerve signaling, and muscle contraction.",
        "low_reasons": [
            "Diarrhea, vomiting, sweating, or diuretic ('water pill') medicines.",
            "Inadequate dietary intake or hormonal causes.",
        ],
        "high_reasons": [
            "Sample hemolysis during blood draw (a common lab artifact).",
            "Reduced kidney clearance or certain BP medicines (ACE inhibitors, ARBs, spironolactone).",
            "Excess potassium supplements or salt substitutes.",
        ],
        "low_actions": [
            "Do not take potassium supplements without a doctor's prescription.",
            "Seek prompt medical advice — especially if experiencing muscle weakness, cramps, or palpitations.",
        ],
        "high_actions": [
            "Do not stop prescribed heart or BP medicines on your own, but contact your doctor promptly to ask if urgent repeat testing is needed.",
            "Avoid potassium-rich salt substitutes until reviewed by your physician.",
        ],
        "reference_source": "MedlinePlus Potassium Blood Test / Standard Lab References.",
    },
    {
        "key": "tsh",
        "display_name": "TSH (Thyroid Stimulating Hormone)",
        "aliases": ["tsh", "thyroid stimulating hormone", "s. tsh", "serum tsh"],
        "unit_family": "uIU/mL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "TSH varies with age, pregnancy trimester, time of day, and high-dose biotin supplements (which can distort results).",
        "what_it_measures": "Measures the hormone from your brain's pituitary gland that signals your thyroid gland how hard to work.",
        "low_reasons": [
            "An overactive thyroid (hyperthyroidism) or excess thyroid hormone replacement.",
            "Rarely, pituitary changes or interference from high-dose biotin supplements.",
        ],
        "high_reasons": [
            "An underactive thyroid (hypothyroidism) or insufficient thyroid replacement.",
            "Temporary recovery from illness or certain medications.",
        ],
        "low_actions": [
            "Discuss with your doctor whether Free T3/T4 testing is needed. Never adjust thyroid tablets on your own.",
        ],
        "high_actions": [
            "Consult your doctor — they may check Free T4 and thyroid antibodies before deciding on next steps.",
            "Inform your lab/doctor if you take biotin supplements.",
        ],
        "reference_source": "MedlinePlus TSH Test / NHS Thyroid Function Guide.",
    },
    {
        "key": "alt",
        "display_name": "ALT (SGPT)",
        "aliases": ["alt", "sgpt", "alanine aminotransferase"],
        "unit_family": "U/L",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Liver enzymes are evaluated together with AST, ALP, bilirubin, alcohol history, and current medications.",
        "what_it_measures": "Measures an enzyme found mainly inside liver cells; higher blood levels can indicate liver cell irritation.",
        "low_reasons": [
            "Mildly low values are generally not clinically concerning.",
        ],
        "high_reasons": [
            "Fatty liver disease, recent viral illness, alcohol consumption, or strenuous exercise.",
            "Side effect of certain prescription or over-the-counter medicines (or herbal products).",
        ],
        "low_actions": [
            "Usually no special action needed unless your doctor flags other related results.",
        ],
        "high_actions": [
            "Avoid alcohol and unnecessary painkillers or unverified herbal supplements.",
            "Share a complete list of all medicines and supplements with your doctor and ask if a repeat test or ultrasound is appropriate.",
        ],
        "reference_source": "MedlinePlus ALT Blood Test / NHS Liver Function Tests.",
    },
    {
        "key": "ast",
        "display_name": "AST (SGOT)",
        "aliases": ["ast", "sgot", "aspartate aminotransferase"],
        "unit_family": "U/L",
        "critical_low": None,
        "critical_high": None,
        "context_note": "AST is found in the liver, heart, and muscles — heavy exercise can temporarily elevate it.",
        "what_it_measures": "Measures an enzyme present in liver and muscle cells that helps reflect tissue stress or irritation.",
        "low_reasons": [
            "Mildly low levels are generally harmless.",
        ],
        "high_reasons": [
            "Liver irritation (fatty liver, alcohol, viral illness, medications) or recent intense muscle workout.",
        ],
        "low_actions": [
            "No urgent action is usually required; mention at your routine check-up.",
        ],
        "high_actions": [
            "Avoid alcohol and unprescribed pain relievers or herbal products until reviewed by a doctor.",
            "Ask your doctor to interpret AST alongside ALT and bilirubin.",
        ],
        "reference_source": "MedlinePlus AST Test / NHS Liver Function Tests.",
    },
    {
        "key": "uric_acid",
        "display_name": "Uric Acid",
        "aliases": ["uric acid", "serum uric acid"],
        "unit_family": "mg/dL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Reference ranges differ slightly between men and women.",
        "requires_sex_note": True,
        "what_it_measures": "Measures uric acid, a waste product formed when the body breaks down purines found in certain foods and cells.",
        "low_reasons": [
            "Usually harmless and uncommon; may relate to certain medications or dietary patterns.",
        ],
        "high_reasons": [
            "Purine-rich diet (red meat, organ meats, seafood), sugary drinks, or alcohol.",
            "Dehydration, reduced kidney clearance, excess weight, or certain diuretics.",
        ],
        "low_actions": [
            "Mention at a routine visit if unexpectedly low.",
        ],
        "high_actions": [
            "Stay well hydrated with water, limit sugary drinks and alcohol, and discuss purine-moderating habits with your doctor.",
            "Ask your doctor whether treatment is needed (elevated uric acid without symptoms does not always require medicine).",
        ],
        "reference_source": "MedlinePlus Uric Acid Test / Standard Rheumatology Guidance.",
    },
    {
        "key": "vitamin_d",
        "display_name": "Vitamin D (25-OH)",
        "aliases": ["vitamin d", "25-oh vitamin d", "25 hydroxy vitamin d", "vit d", "cholecalciferol"],
        "unit_family": "ng/mL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Ensure the unit is ng/mL vs nmol/L, as the numeric ranges differ dramatically.",
        "what_it_measures": "Measures stored vitamin D, which supports calcium absorption, bone strength, and immune function.",
        "low_reasons": [
            "Limited sunlight exposure, indoor lifestyle, darker skin pigmentation, or low dietary intake.",
            "Digestive absorption issues or certain long-term medications.",
        ],
        "high_reasons": [
            "Usually from taking excessive unsupervised vitamin D supplements over time.",
        ],
        "low_actions": [
            "Ask your doctor before starting any high-dose vitamin D supplement — dosing should match your lab level.",
            "Safe, brief morning sunlight exposure and balanced nutrition may help support healthy levels.",
        ],
        "high_actions": [
            "Pause any unsupervised vitamin D supplements and consult your doctor promptly to check calcium levels too.",
        ],
        "reference_source": "MedlinePlus Vitamin D Test / NHS Vitamin D Guidance.",
    },
    {
        "key": "vitamin_b12",
        "display_name": "Vitamin B12",
        "aliases": ["vitamin b12", "vit b12", "b12", "cobalamin"],
        "unit_family": "pg/mL",
        "critical_low": None,
        "critical_high": None,
        "context_note": "Long-term use of metformin or acid-reducing PPIs can lower vitamin B12 levels.",
        "what_it_measures": "Measures vitamin B12, needed for healthy nerve fibers, brain function, and red blood cell formation.",
        "low_reasons": [
            "Vegetarian/vegan diets with limited B12-rich foods.",
            "Reduced stomach absorption or long-term use of metformin or PPI acidity medicines.",
        ],
        "high_reasons": [
            "Commonly from recent vitamin B12 supplements or injections; occasionally evaluated further if unsupplemented.",
        ],
        "low_actions": [
            "Consult your doctor before taking B12 supplements or injections to confirm whether dietary or absorption causes apply.",
        ],
        "high_actions": [
            "Share all recent supplements or multivitamins with your doctor for proper interpretation.",
        ],
        "reference_source": "MedlinePlus Vitamin B12 Test / NHS Guide.",
    },
    {
        "key": "calcium",
        "display_name": "Serum Calcium",
        "aliases": ["calcium", "serum calcium", "total calcium"],
        "unit_family": "mg/dL",
        "critical_low": 6.5,
        "critical_high": 13.0,
        "critical_source": "Standard Clinical Laboratory Critical Value Thresholds.",
        "context_note": "Doctors often interpret total calcium alongside blood albumin and vitamin D levels.",
        "what_it_measures": "Measures calcium in the blood, important for bones, muscles, nerves, and heart function.",
        "low_reasons": [
            "Low vitamin D, parathyroid changes, kidney conditions, or low albumin levels.",
        ],
        "high_reasons": [
            "Overactive parathyroid gland, excess vitamin D/calcium supplements, dehydration, or other medical causes.",
        ],
        "low_actions": [
            "Do not self-supplement high-dose calcium; discuss evaluation (such as vitamin D and albumin) with your doctor.",
        ],
        "high_actions": [
            "Review all calcium or vitamin D supplements with your doctor and seek prompt evaluation.",
        ],
        "reference_source": "MedlinePlus Calcium Blood Test / Standard Lab References.",
    },
]

_NUM_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")
_RANGE_RE = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*([+-]?\d+(?:\.\d+)?)(?:\s*/\s*\d+(?:\.\d+)?)?\s*$",
    re.IGNORECASE,
)
_UPPER_RE = re.compile(r"^\s*(?:<=|≤|<)\s*([+-]?\d+(?:\.\d+)?)\s*$")
_LOWER_RE = re.compile(r"^\s*(?:>=|≥|>)\s*([+-]?\d+(?:\.\d+)?)\s*$")


def _normalize_unit(unit: str | None) -> str:
    return (unit or "").strip().lower().replace(" ", "").replace("μ", "u").replace("µ", "u")


def _units_match(supplied_unit: str | None, expected_family: str | None) -> bool:
    """Ensure critical thresholds are ONLY applied when units genuinely match."""
    if not supplied_unit or not expected_family:
        return False
    u = _normalize_unit(supplied_unit)
    f = _normalize_unit(expected_family)
    if u == f:
        return True
    aliases = {
        "meq/l": {"meq/l", "mmol/l"},  # monovalent Na+ and K+ are 1:1
        "/cumm": {"/cumm", "/ul", "cells/ul", "cells/cumm", "/mm3", "cells/mm3"},
        "uiu/ml": {"uiu/ml", "miu/l"},
    }
    return u in aliases.get(f, {f})


def match_guidance_profile(test_name: str) -> dict | None:
    """Match a laboratory test name to a curated educational profile."""
    cleaned = re.sub(r"\s+", " ", (test_name or "").strip().lower())
    if not cleaned:
        return None
    best = None
    best_len = 0
    for profile in LAB_GUIDANCE_PROFILES:
        for alias in profile["aliases"]:
            if cleaned == alias:
                return profile
            if alias in cleaned and len(alias) > best_len:
                best = profile
                best_len = len(alias)
    return best


def parse_numeric_value(raw_value) -> float | None:
    """Parse a clean numeric lab result. Returns None for garbled or non-numeric values."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    text = str(raw_value).strip().replace(",", "")
    if not text:
        return None
    # Strip trailing '%' only when purely numeric before it
    if text.endswith("%") and _NUM_RE.match(text[:-1].strip()):
        text = text[:-1].strip()
    if not _NUM_RE.match(text):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_reference_range(
    ref_text: str | None,
    ref_low=None,
    ref_high=None,
) -> tuple[float | None, float | None, str]:
    """Parse supplied reference range bounds. NEVER invents missing bounds."""
    low = parse_numeric_value(ref_low)
    high = parse_numeric_value(ref_high)
    text = (ref_text or "").strip()

    if low is not None or high is not None:
        if not text:
            if low is not None and high is not None:
                text = f"{low:g} – {high:g}"
            elif high is not None:
                text = f"< {high:g}"
            else:
                text = f"> {low:g}"
        return low, high, text

    if not text:
        return None, None, ""

    # Strip common non-numeric prefixes (e.g. "—-:", "= Male:", "Ref:") and trailing units (e.g. "%", "g/dL", "X 10^6/uL")
    clean = re.sub(
        r"^(?:[=—–\-:;|•\s]*|(?:ref(?:erence)?(?:\s*range)?|male|female|adult|children|normal)\s*[:\-]?\s*)+",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    clean = re.sub(
        r"\s*(?:%|mg/dL|g/dL|gm/dL|mmol/L|mEq/L|U/L|IU/L|fL|pg|ng/mL|pg/mL|[xX×]\s*\S+/\S+)\s*$",
        "",
        clean,
        flags=re.IGNORECASE,
    ).strip()
    # Handle comma thousands separator (e.g. "4,000 - 11,000") vs comma decimal (e.g. "83,0-101")
    clean = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", clean)
    clean = re.sub(r"(?<=\d),(?=\d{1,2}(?:\D|$))", ".", clean)

    m = _RANGE_RE.match(clean)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if lo <= hi:
            return lo, hi, f"{lo:g} – {hi:g}"
        return None, None, text

    m = _UPPER_RE.match(clean)
    if m:
        hi = float(m.group(1))
        return None, hi, f"<= {hi:g}"

    m = _LOWER_RE.match(clean)
    if m:
        lo = float(m.group(1))
        return lo, None, f">= {lo:g}"

    return None, None, text


def evaluate_lab_result(row: dict, context: dict | None = None) -> dict:
    """Compare one lab result against its supplied reference range and build safe guidance."""
    context = context or {}
    test_name = (row.get("test_name") or "").strip()
    value_raw = str(row.get("value_raw") if row.get("value_raw") is not None else row.get("value") or "").strip()
    unit = (row.get("unit") or "").strip()

    value_num = parse_numeric_value(value_raw)
    ref_low, ref_high, ref_text = parse_reference_range(
        row.get("ref_text") or row.get("reference_range"),
        row.get("ref_low"),
        row.get("ref_high"),
    )

    profile = match_guidance_profile(test_name)
    context_notes: list[str] = []
    if profile and profile.get("context_note"):
        context_notes.append(profile["context_note"])
    if profile and profile.get("requires_sex_note") and not (context.get("patient_sex") or "").strip():
        context_notes.append("Patient sex was not provided — verify that the laboratory's reference range matches the patient.")
    if profile and profile.get("requires_fasting_note") and (context.get("fasting_status") or "").strip().lower() in ("", "unknown", "unspecified"):
        context_notes.append("Fasting status was not specified — confirm whether the sample was taken fasting or after food.")

    source_note = (
        profile["reference_source"]
        if profile
        else "Comparison based strictly on the reference range supplied in your laboratory report."
    )

    # Priority 1 vs Priority 2: Reference range source tracking
    ref_clean = (ref_text or "").strip()
    is_missing_range = ref_clean == "" or ref_clean.lower() in ("not supplied", "reference range not supplied", "n/a", "none", "-", "—")
    ref_source = "uploaded_report"
    ref_source_detail = "Extracted from your uploaded laboratory report."

    if value_num is not None and is_missing_range and ref_low is None and ref_high is None:
        fallback = lookup_fallback_reference_range(
            test_name=test_name,
            unit=unit,
            patient_age=context.get("patient_age"),
            patient_sex=context.get("patient_sex"),
        )
        if fallback is not None:
            ref_low = fallback["ref_low"]
            ref_high = fallback["ref_high"]
            ref_text = fallback["ref_text"]
            ref_source = "reference_database"
            ref_source_detail = f"Medical reference database ({fallback['source']}). {fallback['notes']}"
            source_note = ref_source_detail
            context_notes.append(
                "Note: This reference range came from MediAssist AI's local medical reference database because the original report did not supply one. Confirm with your lab."
            )
            is_missing_range = False
        else:
            return {
                "test_name": test_name or "Unnamed Test",
                "value_raw": value_raw or "—",
                "value_num": value_num,
                "unit": unit,
                "ref_low": None,
                "ref_high": None,
                "ref_text": "Reference range not supplied",
                "ref_source": "unavailable",
                "comparison_status": "reference_range_unavailable",
                "alert_level": "no_range",
                "direction": None,
                "needs_verification": False,
                "guidance": {
                    "normal_message": None,
                    "ref_source": "unavailable",
                    "ref_source_detail": "No applicable reference range was found on the report or in the local database.",
                    "what_happened": (
                        f"{test_name} ({value_raw} {unit}) was read cleanly, but no applicable reference range "
                        "was available."
                    ),
                    "what_it_means": (
                        profile["what_it_measures"]
                        if profile
                        else "This value was extracted cleanly, but cannot be classified without an applicable reference range."
                    ),
                    "possible_reasons": [
                        "The laboratory report did not print a reference range for this specific parameter.",
                        "Reference ranges depend on laboratory method, age, sex, and unit.",
                    ],
                    "what_you_can_do": [
                        "Do not assume a missing reference range means the result is normal.",
                        "Ask your doctor or the laboratory for the applicable reference range.",
                    ],
                    "when_to_seek_help": "Discuss this result with your doctor alongside the rest of your report.",
                    "context_notes": context_notes,
                    "educational_note": EDUCATIONAL_NOTE,
                    "source_note": source_note,
                },
            }

    # Case 1B: Readable value, malformed/unparseable reference range -> try verified DB fallback; else 'Not available' / 'not_evaluated'
    # NEVER send a readable extracted value to Verification solely because the reference range is missing or unparseable.
    if value_num is not None and (ref_low is None and ref_high is None):
        fallback = lookup_fallback_reference_range(
            test_name=test_name,
            unit=unit,
            patient_age=context.get("patient_age"),
            patient_sex=context.get("patient_sex"),
        )
        if fallback is not None:
            ref_low = fallback["ref_low"]
            ref_high = fallback["ref_high"]
            ref_text = fallback["ref_text"]
            ref_source = "reference_database"
            ref_source_detail = f"Medical reference database ({fallback['source']}). Original printed range ('{ref_clean}') could not be parsed cleanly."
            source_note = ref_source_detail
        else:
            return {
                "test_name": test_name or "Unnamed Test",
                "value_raw": value_raw or "—",
                "value_num": value_num,
                "unit": unit,
                "ref_low": None,
                "ref_high": None,
                "ref_text": "Not available",
                "ref_source": "unavailable",
                "comparison_status": "not_evaluated",
                "alert_level": "no_range",
                "direction": None,
                "needs_verification": False,
                "guidance": {
                    "normal_message": None,
                    "ref_source": "unavailable",
                    "raw_ref_text": ref_clean,
                    "ref_source_detail": f"No reliable reference range available (original OCR text: '{ref_clean}').",
                    "what_happened": f"{test_name} ({value_raw} {unit}) was extracted cleanly, but no reliable reference range was available for comparison.",
                    "what_it_means": (
                        profile["what_it_measures"]
                        if profile
                        else "This value was extracted cleanly, but was not evaluated because no reliable reference range was available."
                    ),
                    "possible_reasons": ["The printed reference range could not be parsed reliably or was absent from the report."],
                    "what_you_can_do": ["Compare with the printed reference range on your original lab report or ask your doctor."],
                    "when_to_seek_help": "Discuss this result with your doctor alongside the rest of your report.",
                    "context_notes": context_notes,
                    "educational_note": EDUCATIONAL_NOTE,
                    "source_note": source_note,
                },
            }

    # Case 1C: Genuine OCR extraction failure (unreadable / non-numeric observed value or missing name) -> Verification
    if value_num is None:
        reason = "The result value is missing or could not be read reliably as a number."
        return {
            "test_name": test_name or "Unnamed Test",
            "value_raw": value_raw or "—",
            "value_num": value_num,
            "unit": unit,
            "ref_low": ref_low,
            "ref_high": ref_high,
            "ref_text": ref_text or "Not available",
            "ref_source": "unavailable",
            "comparison_status": "unable_to_determine",
            "alert_level": "verification",
            "direction": None,
            "needs_verification": True,
            "guidance": {
                "normal_message": None,
                "ref_source": "unavailable",
                "ref_source_detail": reason,
                "what_happened": f"Needs verification — {reason}",
                "what_it_means": (
                    profile["what_it_measures"]
                    if profile
                    else "This system does not invent values or guess unclear numbers."
                ),
                "possible_reasons": ["The scanned result value was incomplete, ambiguous, or non-numeric."],
                "what_you_can_do": ["Check the exact value directly on the original report and use Edit if needed."],
                "when_to_seek_help": "Review with your doctor — do not assume an unverified result is normal.",
                "context_notes": context_notes,
                "educational_note": EDUCATIONAL_NOTE,
                "source_note": source_note,
            },
        }

    # Case 2: Determine within / below / above using ONLY the supplied reference range
    direction = None
    if ref_low is not None and value_num < ref_low:
        comparison_status = "below_range"
        direction = "below"
    elif ref_high is not None and value_num > ref_high:
        comparison_status = "above_range"
        direction = "above"
    else:
        comparison_status = "within_range"

    # Case 3: GREEN — Within supplied reference range
    if comparison_status == "within_range":
        return {
            "test_name": test_name,
            "value_raw": value_raw,
            "value_num": value_num,
            "unit": unit,
            "ref_low": ref_low,
            "ref_high": ref_high,
            "ref_text": ref_text,
            "ref_source": ref_source,
            "comparison_status": "within_range",
            "alert_level": "normal",
            "direction": None,
            "needs_verification": False,
            "guidance": {
                "normal_message": f"Within the reference range ({ref_text} {unit}).".strip(),
                "ref_source": ref_source,
                "ref_source_detail": ref_source_detail,
                "what_happened": None,
                "what_it_means": (
                    profile["what_it_measures"]
                    if profile
                    else "This test result falls within the reference range printed on your report."
                ),
                "possible_reasons": [],
                "what_you_can_do": [
                    "Continue routine health check-ups and share the full report with your doctor."
                ],
                "when_to_seek_help": "No immediate alert based on this value alone. Contact a doctor if you still have symptoms.",
                "context_notes": context_notes,
                "educational_note": EDUCATIONAL_NOTE,
                "source_note": source_note,
            },
        }

    # Case 4: Outside supplied range — check VALIDATED critical thresholds ONLY if unit matches
    is_critical = False
    critical_note = None
    if profile and _units_match(unit, profile.get("unit_family")):
        c_low = profile.get("critical_low")
        c_high = profile.get("critical_high")
        if direction == "below" and c_low is not None and value_num < c_low:
            is_critical = True
            critical_note = f"Value is below a validated critical threshold (< {c_low:g} {profile['unit_family']})."
        elif direction == "above" and c_high is not None and value_num > c_high:
            is_critical = True
            critical_note = f"Value is above a validated critical threshold (> {c_high:g} {profile['unit_family']})."

    alert_level = "critical" if is_critical else "attention"
    val_label = f"{value_num:g} {unit}".strip()
    range_label = f"{ref_text} {unit}".strip()

    if direction == "above":
        what_happened = f"Your {test_name} value ({val_label}) is above the supplied reference range ({range_label})."
        possible_reasons = (
            profile["high_reasons"]
            if profile
            else [
                "Temporary factors such as hydration, recent meals, stress, or minor illness.",
                "A medication effect or an underlying health condition that needs a doctor's review.",
                "These are general possibilities only — not a diagnosis.",
            ]
        )
        actions = (
            profile["high_actions"]
            if profile
            else [
                "Review this result together with your other test values and symptoms.",
                "Discuss the finding with a qualified doctor and ask whether repeat testing is needed.",
                "Do not start, stop, or change any prescribed medicine based on a single lab number.",
            ]
        )
    else:
        what_happened = f"Your {test_name} value ({val_label}) is below the supplied reference range ({range_label})."
        possible_reasons = (
            profile["low_reasons"]
            if profile
            else [
                "Normal individual variation, recent illness, hydration, or lab-specific factors.",
                "Nutritional, metabolic, or medical factors requiring proper evaluation.",
                "These are general possibilities only — not a diagnosis.",
            ]
        )
        actions = (
            profile["low_actions"]
            if profile
            else [
                "Verify the printed value and unit on the original report.",
                "Discuss this result with a qualified healthcare professional.",
                "Do not self-medicate or start supplements without confirming the cause.",
            ]
        )

    if is_critical:
        when_to_seek = (
            f"URGENT / PROMPT MEDICAL ATTENTION: {critical_note} "
            "First verify the result is not a lab/entry error, and contact your doctor or "
            "emergency medical services promptly — especially if you feel unwell."
        )
        source_used = f"{source_note} Critical threshold: {profile['critical_source']}"
    else:
        when_to_seek = (
            "Schedule a routine or timely consultation with your doctor to review this result "
            "in context. Seek prompt care if you develop concerning symptoms."
        )
        source_used = source_note

    return {
        "test_name": test_name,
        "value_raw": value_raw,
        "value_num": value_num,
        "unit": unit,
        "ref_low": ref_low,
        "ref_high": ref_high,
        "ref_text": ref_text,
        "ref_source": ref_source,
        "comparison_status": comparison_status,
        "alert_level": alert_level,
        "direction": direction,
        "needs_verification": False,
        "guidance": {
            "normal_message": None,
            "ref_source": ref_source,
            "ref_source_detail": ref_source_detail,
            "what_happened": what_happened,
            "what_it_means": (
                profile["what_it_measures"]
                if profile
                else f"This test compares {test_name} against your laboratory's supplied reference interval."
            ),
            "possible_reasons": possible_reasons,
            "what_you_can_do": actions,
            "when_to_seek_help": when_to_seek,
            "context_notes": context_notes,
            "educational_note": EDUCATIONAL_NOTE,
            "source_note": source_used,
        },
    }


def build_report_summary(results: list[dict]) -> dict:
    """Compute aggregate warning counts and simple-language Important Findings."""
    total = len(results)
    normal = sum(1 for r in results if r["comparison_status"] == "within_range")
    above = sum(1 for r in results if r["comparison_status"] == "above_range")
    below = sum(1 for r in results if r["comparison_status"] == "below_range")
    verification = sum(1 for r in results if r["comparison_status"] == "unable_to_determine")
    range_unavailable = sum(1 for r in results if r["comparison_status"] in ("reference_range_unavailable", "not_evaluated"))
    critical = sum(1 for r in results if r["alert_level"] == "critical")

    important_findings: list[dict] = []
    for r in results:
        if r["alert_level"] == "critical":
            important_findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "critical",
                    "summary": r["guidance"]["what_happened"] + " Prompt medical assessment is strongly advised.",
                }
            )
        elif r["alert_level"] == "attention":
            important_findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "attention",
                    "summary": r["guidance"]["what_happened"],
                }
            )
        elif r["alert_level"] == "verification":
            important_findings.append(
                {
                    "test_name": r["test_name"],
                    "alert_level": "verification",
                    "summary": f"{r['test_name']}: unable to determine — verify the value and reference range on your original report.",
                }
            )

    return {
        "total_tests": total,
        "normal_count": normal,
        "above_count": above,
        "below_count": below,
        "verification_count": verification,
        "range_unavailable_count": range_unavailable,
        "critical_count": critical,
        "important_findings": important_findings,
    }


# Regex supporting pasted lines like:
# "Haemoglobin: 10.2 g/dL (12.0 - 15.5)" or "Glucose 148 mg/dL 70-100"
_LINE_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9\s\(\)/\-+\.]{1,50}?)"
    r"[\s:,\t]+(?P<val>[^\s,;()]+)"
    r"(?:[\s]+(?P<unit>[A-Za-z/%µμ0-9\^\+\-]+))?"
    r"(?:[\s\(,;]*(?:ref(?:erence)?[\s:]*)?(?P<ref>(?:<=|>=|<|>|≤|≥)?\s*\d+(?:\.\d+)?(?:\s*(?:-|–|—|to)\s*\d+(?:\.\d+)?)?)[\s\)]*)?$",
    re.IGNORECASE,
)


def parse_raw_report_text(raw_text: str) -> list[dict]:
    """Best-effort structured parser for pasted lab report text.

    Lines that are incomplete or missing ranges are preserved as-is so the evaluator
    marks them 'unable_to_determine' instead of dropping or inventing values.
    """
    rows: list[dict] = []
    for line in (raw_text or "").splitlines():
        clean = line.strip()
        if not clean:
            continue
        m = _LINE_PATTERN.match(clean)
        if m:
            rows.append(
                {
                    "test_name": m.group("name").strip(" :-"),
                    "value_raw": m.group("val").strip(),
                    "unit": (m.group("unit") or "").strip(),
                    "ref_text": (m.group("ref") or "").strip(),
                }
            )
        else:
            rows.append(
                {
                    "test_name": clean[:60],
                    "value_raw": "",
                    "unit": "",
                    "ref_text": "",
                }
            )
    return rows
