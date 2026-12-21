"""Shared builder and standard reference strings for the medicine catalog."""

STANDARD_DISCLAIMER = (
    "Educational information only. This reference does not provide personal medical "
    "advice, diagnosis, or dosage recommendations. Always follow a qualified doctor's "
    "prescription and verify with a licensed pharmacist before starting, stopping, or "
    "combining any medicine."
)

STD_STORAGE = "Store in a cool, dry place below 25–30°C, away from direct sunlight, moisture, and out of reach of children."

SRC_WHO_NLEM = "Reference: WHO Model List of Essential Medicines / National List of Essential Medicines (NLEM India)."
SRC_MEDLINE = "Reference: MedlinePlus Drug Information / Standard Pharmacology Monograph."
SRC_NHS_WHO = "Reference: NHS Medicines A–Z / WHO Model List of Essential Medicines."
SRC_NLEM = "Reference: National List of Essential Medicines (NLEM India) / Indian Pharmacopoeia monograph."


def med(
    name: str,
    generic_name: str,
    brand_names: str,
    category: str,
    dosage_forms: str,
    general_purpose: str,
    common_uses: str,
    mechanism_of_action: str,
    side_effects: str,
    precautions: str,
    contraindications: str,
    drug_interactions: str,
    storage_info: str = STD_STORAGE,
    source_note: str = SRC_WHO_NLEM,
) -> dict:
    """Create a normalized medicine record dict ready for SQLite seeding."""
    return {
        "name": name,
        "generic_name": generic_name,
        "brand_names": brand_names,
        "category": category,
        "dosage_forms": dosage_forms,
        "general_purpose": general_purpose,
        "common_uses": common_uses,
        "mechanism_of_action": mechanism_of_action,
        "side_effects": side_effects,
        "precautions": precautions,
        "contraindications": contraindications,
        "drug_interactions": drug_interactions,
        "storage_info": storage_info,
        "disclaimer": STANDARD_DISCLAIMER,
        "source_note": source_note,
    }
