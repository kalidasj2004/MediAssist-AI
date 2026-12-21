"""Idempotent seeding and safe enrichment of the MediAssist AI medicine catalog.

Preserves all existing medicine IDs while enriching the original 12 records with
brand names, dosage forms, mechanism of action, contraindications, drug
interactions, and storage information. Avoids duplicates via UNIQUE(name).
"""

from app.medicine_catalog import ALL_MEDICINES


def seed_medicines(conn) -> None:
    """Insert missing medicines and enrich existing rows without creating duplicates."""
    for entry in ALL_MEDICINES:
        conn.execute(
            """
            INSERT INTO medicines (
                name, generic_name, brand_names, category, dosage_forms,
                general_purpose, common_uses, mechanism_of_action,
                side_effects, precautions, contraindications, drug_interactions,
                storage_info, disclaimer, source_note
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                generic_name = excluded.generic_name,
                brand_names = CASE WHEN medicines.brand_names = '' THEN excluded.brand_names ELSE medicines.brand_names END,
                category = excluded.category,
                dosage_forms = CASE WHEN medicines.dosage_forms = '' THEN excluded.dosage_forms ELSE medicines.dosage_forms END,
                general_purpose = excluded.general_purpose,
                common_uses = excluded.common_uses,
                mechanism_of_action = CASE WHEN medicines.mechanism_of_action = '' THEN excluded.mechanism_of_action ELSE medicines.mechanism_of_action END,
                side_effects = excluded.side_effects,
                precautions = excluded.precautions,
                contraindications = CASE WHEN medicines.contraindications = '' THEN excluded.contraindications ELSE medicines.contraindications END,
                drug_interactions = CASE WHEN medicines.drug_interactions = '' THEN excluded.drug_interactions ELSE medicines.drug_interactions END,
                storage_info = CASE WHEN medicines.storage_info = '' THEN excluded.storage_info ELSE medicines.storage_info END,
                disclaimer = excluded.disclaimer,
                source_note = excluded.source_note
            """,
            (
                entry["name"],
                entry["generic_name"],
                entry["brand_names"],
                entry["category"],
                entry["dosage_forms"],
                entry["general_purpose"],
                entry["common_uses"],
                entry["mechanism_of_action"],
                entry["side_effects"],
                entry["precautions"],
                entry["contraindications"],
                entry["drug_interactions"],
                entry["storage_info"],
                entry["disclaimer"],
                entry["source_note"],
            ),
        )
