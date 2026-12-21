"""Aggregated verified medicine catalog for MediAssist AI."""

from app.medicine_catalog.cat_cardio_diabetes import MEDICINES as CARDIO_DIABETES
from app.medicine_catalog.cat_gi_allergy_resp import MEDICINES as GI_ALLERGY_RESP
from app.medicine_catalog.cat_more_india import MEDICINES as MORE_INDIA
from app.medicine_catalog.cat_neuro_skin_vitamins import MEDICINES as NEURO_SKIN_VIT
from app.medicine_catalog.cat_other import MEDICINES as OTHER
from app.medicine_catalog.cat_pain_antibiotics import MEDICINES as PAIN_ANTIBIOTICS


def _build_unique_catalog() -> list[dict]:
    """Combine all category lists while guaranteeing unique medicine names."""
    seen: set[str] = set()
    catalog: list[dict] = []
    for group in (
        PAIN_ANTIBIOTICS,
        GI_ALLERGY_RESP,
        CARDIO_DIABETES,
        NEURO_SKIN_VIT,
        OTHER,
        MORE_INDIA,
    ):
        for entry in group:
            key = entry["name"].strip().lower()
            if key not in seen:
                seen.add(key)
                catalog.append(entry)
    return catalog


ALL_MEDICINES = _build_unique_catalog()
