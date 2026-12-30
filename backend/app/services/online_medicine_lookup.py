"""Online Medicine Lookup Service for the MediAssist AI Prescription Module.

Integrates verified, publicly accessible (no API key) medical sources:
1. NRCeS BHTS (Bharat Health Terminology Service - India, MoHFW / C-DAC Pune)
   FHIR R4 ValueSet/$expand over SNOMED CT Medicinal Products (including India Extension).
   Rate-limited public terminology server; no API key required for dev/testing.
2. RxNorm API (U.S. NLM - International)
   REST /drugs.json (exact SCD/SBD) and /approximateTerm.json (fuzzy fallback).
3. openFDA Drug Label API (U.S. FDA - International)
   REST /drug/label.json providing structured brand/generic/substance/manufacturer,
   indications, adverse reactions, warnings/precautions, contraindications, and interactions.

Note on ABDM Drug Registry (https://drugregistry.abdm.gov.in):
- Its web portal is a public SPA, while programmatic REST APIs require ABDM Sandbox
  onboarding credentials (clientId / clientSecret OAuth2 bearer token). It is NOT scraped
  or bypassed here.

Safety & Privacy Guarantees:
- Sends ONLY the minimum extracted medicine name (and optional strength/dosage form) —
  NEVER patient names, personal details, doctor info, or prescription images.
- Multi-factor matching considers name/brand/generic, active ingredients, strength,
  dosage form, route, and manufacturer where available (never name similarity alone).
- Ambiguous matches return candidates for user confirmation.
- Unknown / failed lookups preserve original OCR text and NEVER fabricate medicine info.
- Completely independent from the local 284-medicine Indian catalog used by the
  Medical Information Module.
"""

from __future__ import annotations

import hashlib
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from rapidfuzz import fuzz
except ImportError:  # pragma: no cover
    fuzz = None

NRCES_BHTS_BASE = "https://www.nrces.in/bhts/api/v1/ts/fhir"
NRCES_MED_VS = "http://snomed.info/sct?fhir_vs=isa/373873005"
RXNORM_BASE = "https://rxnav.nlm.nih.gov/REST"
OPENFDA_LABEL_URL = "https://api.fda.gov/drug/label.json"
DAILYMED_SPL_MEDIA_URL = "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{setid}/media.json"

_NON_PRODUCT_MEDIA_RE = re.compile(
    r"(logo|structure|chemical|formula|fig(?:ure)?|graph|chart|diagram|icon|table|"
    r"equation|signature|sig[-_]|barcode|qr[-_]|symbol|avatar|banner|watermark|mm\d)",
    re.IGNORECASE,
)
_PREFERRED_MEDIA_RE = re.compile(
    r"(carton|bottle|blister|pack(?:age|aging)?|pdp|box|label|vial|tube|tablet|capsule)",
    re.IGNORECASE,
)

DEFAULT_TIMEOUT_SEC = 6.0
CACHE_TTL_FOUND_DAYS = 7
CACHE_TTL_NOT_FOUND_HOURS = 1

_FORM_WORDS = {
    "tablet": ("tablet", "tablets", "tab", "tabs"),
    "capsule": ("capsule", "capsules", "cap", "caps"),
    "syrup": ("syrup", "syp", "oral solution", "oral suspension", "suspension", "solution"),
    "injection": ("injection", "injectable", "inj", "solution for injection", "vial"),
    "cream": ("cream",),
    "gel": ("gel",),
    "ointment": ("ointment", "oint"),
    "drops": ("drops", "drop", "ophthalmic solution", "ear drops"),
    "inhaler": ("inhaler", "inhalation", "aerosol", "rotacap"),
    "patch": ("patch", "transdermal"),
    "spray": ("spray", "nasal spray"),
    "powder": ("powder", "sachet"),
}

_STRENGTH_EXTRACT_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu|%)\b", re.IGNORECASE
)
_NOISE_PREFIX_RE = re.compile(
    r"^(?:\d+[\.\)]\s*)?(?:rx\s*[:\-]?\s*)?(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syrup|inj(?:ection)?|gel|cream|oint(?:ment)?|drops?|inhaler|susp(?:ension)?)\.?\s+",
    re.IGNORECASE,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_query(name: str) -> str:
    s = (name or "").strip()
    s = _NOISE_PREFIX_RE.sub("", s)
    s = _STRENGTH_EXTRACT_RE.sub(" ", s)
    s = re.sub(r"[^A-Za-z0-9\-\s/]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _canonical_form(text: str) -> str:
    low = (text or "").lower()
    for canon, aliases in _FORM_WORDS.items():
        if any(re.search(rf"\b{re.escape(a)}\b", low) for a in aliases):
            return canon
    return ""


def _extract_strength_tokens(text: str) -> set[str]:
    tokens = set()
    for num, unit in _STRENGTH_EXTRACT_RE.findall(text or ""):
        n_clean = str(float(num)).rstrip("0").rstrip(".") if "." in num else num.lstrip("0") or "0"
        tokens.add(f"{n_clean}{unit.lower()}")
    return tokens


def _name_similarity(query: str, target: str) -> float:
    q = (query or "").lower().strip()
    t = (target or "").lower().strip()
    if not q or not t:
        return 0.0
    if q == t:
        return 100.0
    if fuzz is not None:
        return max(
            float(fuzz.token_set_ratio(q, t)),
            float(fuzz.token_sort_ratio(q, t)),
            float(fuzz.ratio(q, t)),
        )
    # Minimal fallback if rapidfuzz is absent
    q_words = set(re.findall(r"[a-z0-9]+", q))
    t_words = set(re.findall(r"[a-z0-9]+", t))
    if not q_words or not t_words:
        return 0.0
    return (len(q_words & t_words) / len(q_words | t_words)) * 100.0


def _clean_label_text(value, max_chars: int = 700) -> str:
    if not value:
        return ""
    text = " ".join(value) if isinstance(value, list) else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_chars:
        cut = text[:max_chars].rsplit(" ", 1)[0]
        return f"{cut}..."
    return text


def _http_get_json(url: str, timeout: float = DEFAULT_TIMEOUT_SEC) -> tuple[dict | None, str | None]:
    """Perform a safe HTTPS GET returning (parsed_json, error_reason)."""
    ctx = ssl.create_default_context()
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MediAssistAI/1.0 (Educational Prescription Lookup)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw), None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None, "not_found"
        if exc.code == 429:
            return None, "rate_limited"
        return None, f"http_{exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return None, f"network_error: {type(exc).__name__}"
    except (json.JSONDecodeError, ValueError):
        return None, "invalid_json"


# ---------- Source Adapters ----------

def _parse_snomed_ingredients_and_strengths(display: str) -> tuple[list[str], str]:
    """Parse ALL active ingredients and their strengths from a SNOMED CT clinical drug display.

    Handles both single drugs and combinations, e.g.:
    'Amoxicillin 500 mg and clavulanic acid (as clavulanate potassium) 125 mg oral tablet'
    -> (['Amoxicillin', 'Clavulanic acid'], '500 mg + 125 mg')
    """
    cleaned = re.sub(r"\s*\([^)]*\)", "", display or "").strip()
    cleaned = re.sub(
        r"\s+(?:oral|intravenous|intramuscular|subcutaneous|topical|ophthalmic|otic|nasal|"
        r"prolonged-release|extended-release|modified-release|delayed-release|gastro-resistant|"
        r"tablet|capsule|solution|suspension|syrup|inhaler|inhalation|powder|cream|ointment|gel|"
        r"drops|spray|patch|only\s+product|containing\s+product)\b.*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip(" ,;-")

    # Remove trailing "-containing product" style descriptors
    parts = re.split(r"\s+and\s+|\s*\+\s*|\s*/\s*|\s*-\s*and\s*", cleaned, flags=re.IGNORECASE)
    ingredients: list[str] = []
    strengths: list[str] = []
    for part in parts:
        p = re.sub(r"-containing$", "", part.strip(), flags=re.IGNORECASE).strip(" ,;-")
        if not p:
            continue
        st_hits = _STRENGTH_EXTRACT_RE.findall(p)
        for n, u in st_hits:
            strengths.append(f"{n} {u}")
        ing = _STRENGTH_EXTRACT_RE.sub("", p).strip(" ,;-")
        ing = re.sub(r"\s+", " ", ing).strip()
        if len(ing) >= 3 and ing.lower() not in {x.lower() for x in ingredients}:
            ingredients.append(ing[:1].upper() + ing[1:])
    return ingredients, " + ".join(strengths)


def _query_nrces_bhts(query: str, timeout: float) -> tuple[list[dict], dict]:
    """Query NRCeS BHTS (India) FHIR R4 terminology server over SNOMED CT medicinal products."""
    meta = {
        "source_key": "nrces_bhts",
        "source_name": "NRCeS BHTS (SNOMED CT)",
        "region": "India",
        "url": NRCES_BHTS_BASE,
        "status": "ok",
        "error": None,
        "result_count": 0,
    }
    params = urllib.parse.urlencode(
        {"url": NRCES_MED_VS, "filter": query, "count": 8, "_format": "json"}
    )
    data, err = _http_get_json(f"{NRCES_BHTS_BASE}/ValueSet/$expand?{params}", timeout=timeout)
    if err:
        meta["status"] = "not_found" if err == "not_found" else "error"
        meta["error"] = None if err == "not_found" else err
        return [], meta

    contains = (data or {}).get("expansion", {}).get("contains", []) or []
    candidates = []
    for item in contains:
        display = (item.get("display") or "").strip()
        code = (item.get("code") or "").strip()
        if not display:
            continue
        # Parse ALL active ingredients & strengths from standardized SNOMED clinical drug displays
        ingredients, strength = _parse_snomed_ingredients_and_strengths(display)
        form = _canonical_form(display)
        route = "Oral" if re.search(r"\boral\b", display, re.I) else (
            "Inhalation" if re.search(r"\binhal|\baerosol\b", display, re.I) else (
                "Intravenous" if re.search(r"\bintravenous\b|\biv\b", display, re.I) else (
                    "Topical" if re.search(r"\btopical\b|\bcutaneous\b", display, re.I) else ""
                )
            )
        )
        generic_label = " + ".join(ingredients) if ingredients else display
        candidates.append(
            {
                "source_key": "nrces_bhts",
                "source_name": "NRCeS BHTS (SNOMED CT)",
                "region": "India",
                "external_code": code,
                "code_system": item.get("system") or "http://snomed.info/sct",
                "display_name": display,
                "brand_name": "",
                "generic_name": generic_label,
                "active_ingredients": ingredients,
                "strength": strength,
                "dosage_form": form,
                "route": route,
                "manufacturer": "",
                "common_uses": "",
                "side_effects": "",
                "precautions": "",
                "contraindications": "",
                "drug_interactions": "",
            }
        )
    meta["result_count"] = len(candidates)
    return candidates, meta


def _query_rxnorm(query: str, timeout: float) -> tuple[list[dict], dict]:
    """Query RxNorm REST API (U.S. NLM - International) exact then approximate fallback."""
    meta = {
        "source_key": "rxnorm",
        "source_name": "RxNorm (U.S. NLM)",
        "region": "International",
        "url": RXNORM_BASE,
        "status": "ok",
        "error": None,
        "result_count": 0,
    }
    q = urllib.parse.quote(query)
    data, err = _http_get_json(f"{RXNORM_BASE}/drugs.json?name={q}", timeout=timeout)
    if err and err != "not_found":
        meta["status"] = "error"
        meta["error"] = err
        return [], meta

    candidates = []
    groups = ((data or {}).get("drugGroup") or {}).get("conceptGroup") or []
    for grp in groups:
        tty = grp.get("tty") or ""
        if tty not in ("SCD", "SBD", "GPCK", "BPCK"):
            continue
        for cp in (grp.get("conceptProperties") or [])[:6]:
            full_name = (cp.get("name") or "").strip()
            rxcui = str(cp.get("rxcui") or "").strip()
            if not full_name:
                continue
            brand_m = re.search(r"\[([^\]]+)\]", full_name)
            brand = brand_m.group(1).strip() if brand_m else ""
            generic_part = re.sub(r"\s*\[[^\]]+\]", "", full_name).strip()
            st_match = _STRENGTH_EXTRACT_RE.findall(generic_part)
            strength = " / ".join(f"{n} {u}" for n, u in st_match) if st_match else ""
            form = _canonical_form(generic_part)
            route = "Oral" if re.search(r"\boral\b", generic_part, re.I) else ""
            ing_parts = [
                re.split(r"\s+\d", seg.strip(), maxsplit=1)[0].strip()
                for seg in generic_part.split("/")
            ]
            ing_clean = [re.sub(r"^\d+\s*hr\s+", "", p, flags=re.I) for p in ing_parts if len(p.strip()) >= 3]
            candidates.append(
                {
                    "source_key": "rxnorm",
                    "source_name": "RxNorm (U.S. NLM)",
                    "region": "International",
                    "external_code": rxcui,
                    "code_system": "RxCUI",
                    "display_name": full_name,
                    "brand_name": brand,
                    "generic_name": ing_clean[0] if len(ing_clean) == 1 else " + ".join(ing_clean),
                    "active_ingredients": ing_clean,
                    "strength": strength,
                    "dosage_form": form,
                    "route": route,
                    "manufacturer": "",
                    "common_uses": "",
                    "side_effects": "",
                    "precautions": "",
                    "contraindications": "",
                    "drug_interactions": "",
                }
            )
            if len(candidates) >= 8:
                break
        if len(candidates) >= 8:
            break

    # Approximate fallback only when exact returned nothing (kept lower priority in scoring)
    if not candidates:
        adata, aerr = _http_get_json(
            f"{RXNORM_BASE}/approximateTerm.json?term={q}&maxEntries=4", timeout=timeout
        )
        if not aerr and adata:
            seen_cui = set()
            for c in ((adata.get("approximateGroup") or {}).get("candidate") or []):
                cui = str(c.get("rxcui") or "")
                score_val = float(c.get("score") or 0)
                if not cui or cui in seen_cui or score_val < 10:
                    continue
                seen_cui.add(cui)
                pdata, perr = _http_get_json(f"{RXNORM_BASE}/rxcui/{cui}/properties.json", timeout=timeout)
                if perr or not pdata:
                    continue
                props = pdata.get("properties") or {}
                pname = (props.get("name") or "").strip()
                if not pname:
                    continue
                candidates.append(
                    {
                        "source_key": "rxnorm",
                        "source_name": "RxNorm (U.S. NLM - approximate)",
                        "region": "International",
                        "external_code": cui,
                        "code_system": "RxCUI",
                        "display_name": pname,
                        "brand_name": "",
                        "generic_name": pname,
                        "active_ingredients": [],
                        "strength": "",
                        "dosage_form": _canonical_form(pname),
                        "route": "",
                        "manufacturer": "",
                        "common_uses": "",
                        "side_effects": "",
                        "precautions": "",
                        "contraindications": "",
                        "drug_interactions": "",
                        "_approximate": True,
                    }
                )
    meta["result_count"] = len(candidates)
    return candidates, meta


def _query_openfda(query: str, timeout: float) -> tuple[list[dict], dict]:
    """Query openFDA Drug Label API (U.S. FDA - International) for structured clinical info."""
    meta = {
        "source_key": "openfda",
        "source_name": "openFDA Drug Label (U.S. FDA)",
        "region": "International",
        "url": OPENFDA_LABEL_URL,
        "status": "ok",
        "error": None,
        "result_count": 0,
    }
    safe_q = query.replace('"', "").strip()
    # Support multi-ingredient combination queries cleanly (e.g. "Amoxicillin + Clavulanic Acid")
    ing_tokens = [
        re.sub(r"\s+", " ", p).strip()
        for p in re.split(r"\s*\+\s*|\s+and\s+|\s*/\s*", safe_q, flags=re.IGNORECASE)
        if len(p.strip()) >= 3
    ]
    if len(ing_tokens) >= 2:
        clauses = " AND ".join(
            f'(openfda.generic_name:"{t}" OR openfda.substance_name:"{t}")'
            for t in ing_tokens[:3]
        )
        search_expr = clauses
    else:
        search_expr = (
            f'openfda.generic_name:"{safe_q}" OR '
            f'openfda.brand_name:"{safe_q}" OR '
            f'openfda.substance_name:"{safe_q}"'
        )
    params = urllib.parse.urlencode({"search": search_expr, "limit": 4})
    data, err = _http_get_json(f"{OPENFDA_LABEL_URL}?{params}", timeout=timeout)
    if err and len(ing_tokens) >= 2:
        # Retry with the broader combined string if strict AND found nothing
        fallback_expr = (
            f'openfda.generic_name:"{safe_q}" OR '
            f'openfda.brand_name:"{safe_q}"'
        )
        params = urllib.parse.urlencode({"search": fallback_expr, "limit": 4})
        data, err = _http_get_json(f"{OPENFDA_LABEL_URL}?{params}", timeout=timeout)
    if err:
        meta["status"] = "not_found" if err == "not_found" else "error"
        meta["error"] = None if err == "not_found" else err
        return [], meta

    results = (data or {}).get("results") or []
    candidates = []
    for doc in results:
        of = doc.get("openfda") or {}
        brands = of.get("brand_name") or []
        generics = of.get("generic_name") or []
        substances = of.get("substance_name") or []
        routes = of.get("route") or []
        manufacturers = of.get("manufacturer_name") or []

        display = brands[0] if brands else (generics[0] if generics else (substances[0] if substances else ""))
        if not display:
            continue

        uses = _clean_label_text(doc.get("indications_and_usage"))
        side_fx = _clean_label_text(doc.get("adverse_reactions"))
        precautions = _clean_label_text(
            doc.get("warnings_and_cautions") or doc.get("warnings") or doc.get("precautions")
        )
        contra = _clean_label_text(doc.get("contraindications"))
        interactions = _clean_label_text(doc.get("drug_interactions"))

        dosage_text = _clean_label_text(doc.get("dosage_and_administration"), max_chars=240)
        form = _canonical_form(display + " " + dosage_text)
        candidates.append(
            {
                "source_key": "openfda",
                "source_name": "openFDA Drug Label (U.S. FDA)",
                "region": "International",
                "external_code": (of.get("spl_set_id") or [""])[0],
                "code_system": "FDA SPL Set ID",
                "display_name": display,
                "brand_name": brands[0] if brands else "",
                "generic_name": generics[0] if generics else "",
                "active_ingredients": [s.title() for s in substances[:6]],
                "strength": "",
                "dosage_form": form,
                "route": ", ".join(r.title() for r in routes[:2]),
                "manufacturer": manufacturers[0] if manufacturers else "",
                "common_uses": uses,
                "side_effects": side_fx,
                "precautions": precautions,
                "contraindications": contra,
                "drug_interactions": interactions,
            }
        )
    meta["result_count"] = len(candidates)
    return candidates, meta


# ---------- Multi-Factor Scoring & Merging ----------

def _score_candidate(
    cand: dict,
    query_name: str,
    query_strength: str,
    query_form: str,
) -> tuple[float, list[str]]:
    """Multi-factor match score (0-100) using name, ingredients, strength, form, and route."""
    reasons: list[str] = []
    q_low = query_name.lower().strip()

    name_scores = [_name_similarity(q_low, cand.get("display_name", ""))]
    if cand.get("generic_name"):
        name_scores.append(_name_similarity(q_low, cand["generic_name"]))
    if cand.get("brand_name"):
        name_scores.append(_name_similarity(q_low, cand["brand_name"]))
    for ing in (cand.get("active_ingredients") or []):
        name_scores.append(_name_similarity(q_low, ing))
    base_name_score = max(name_scores) if name_scores else 0.0

    # Weight name/ingredient heavily (up to 78 pts) then refine with strength/form/route
    score = base_name_score * 0.78
    if base_name_score >= 95:
        reasons.append("Exact name/ingredient match")
    elif base_name_score >= 80:
        reasons.append("Strong name/ingredient match")

    # Factor 2: Active ingredient explicit token check
    q_words = [w for w in re.findall(r"[a-z]{4,}", q_low)]
    ing_blob = " ".join(cand.get("active_ingredients") or []).lower()
    if q_words and ing_blob and all(w in ing_blob for w in q_words):
        score += 12.0
        reasons.append("Active ingredient confirmed")

    # Factor 3: Strength check (bonus on match, small penalty on mismatch)
    q_strengths = _extract_strength_tokens(query_strength)
    c_strengths = _extract_strength_tokens(cand.get("strength", "") + " " + cand.get("display_name", ""))
    if q_strengths and c_strengths:
        if q_strengths & c_strengths:
            score += 8.0
            reasons.append("Strength matched")
        else:
            score -= 10.0
            reasons.append("Different strength")

    # Factor 4: Dosage form check
    q_form = _canonical_form(query_form)
    c_form = _canonical_form(cand.get("dosage_form", "") + " " + cand.get("display_name", ""))
    if q_form and c_form:
        if q_form == c_form:
            score += 6.0
            reasons.append("Dosage form matched")
        else:
            score -= 8.0
            reasons.append("Different dosage form")

    # Factor 5: Slight preference for Indian national terminology source on ties
    if cand.get("region") == "India":
        score += 2.0

    if cand.get("_approximate"):
        score -= 8.0
        reasons.append("Approximate spelling match")

    # Clinical completeness bonus when official drug label fields are present
    if cand.get("common_uses") or cand.get("precautions"):
        score += 2.0

    return round(max(0.0, min(100.0, score)), 1), reasons


def _deduplicate_candidates(candidates: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for c in candidates:
        key = (
            c.get("source_key", ""),
            re.sub(r"\s+", " ", (c.get("display_name") or "").lower().strip()),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


# ---------- SQLite Caching ----------

def _detect_fallback_form(dosage_form: str, display_name: str = "", route: str = "") -> str:
    """Select the most accurate 3D illustration category from actual dosage form/display text."""
    blob = f"{dosage_form} {display_name} {route}".lower()
    if any(k in blob for k in ("capsule", "cap ", "softgel")):
        return "capsule"
    if any(k in blob for k in ("inhaler", "inhalation", "aerosol", "rotacap")):
        return "inhaler"
    if any(k in blob for k in ("nasal spray", "spray")):
        return "spray"
    if any(k in blob for k in ("drop", "ophthalmic", "otic")):
        return "drops"
    if any(k in blob for k in ("inject", "vial", "ampoule", "infusion", "intravenous", "intramuscular", "subcutaneous")):
        return "injection"
    if any(k in blob for k in ("cream", "ointment", "gel", "lotion", "topical")):
        return "cream"
    if any(k in blob for k in ("syrup", "suspension", "oral solution", "elixir", "liquid")):
        return "syrup"
    if any(k in blob for k in ("patch", "transdermal")):
        return "patch"
    if any(k in blob for k in ("sachet", "powder", "granules")):
        return "powder"
    if any(k in blob for k in ("tablet", "tab", "caplet", "oral")):
        return "tablet"
    return "medicine"


def _resolve_product_image(
    match_obj: dict | None,
    clinical_info: dict | None,
    query_strength: str,
    query_form: str,
    timeout: float = 5.0,
) -> dict:
    """Retrieve a verified pharmaceutical packaging/label image via DailyMed SPL Media API.

    Safety & matching guarantees:
    - Uses openFDA's verified `spl_set_id` directly (never scrapes retail sites).
    - Filters out manufacturer logos, chemical structure diagrams, charts, and figures.
    - Refuses to mark a mismatched strength/formulation as an exact product match.
    - Always returns a structured fallback descriptor for the 3D dosage-form illustration.
    """
    display = (match_obj or {}).get("display_name") or ""
    route = (match_obj or {}).get("route") or (clinical_info or {}).get("route") or ""
    c_form = (match_obj or {}).get("dosage_form") or query_form or ""
    fallback_form = _detect_fallback_form(c_form, display, route)

    fallback = {
        "has_actual_image": False,
        "image_url": None,
        "source_name": None,
        "region": None,
        "spl_set_id": None,
        "brand_name": (clinical_info or {}).get("brand_name") or (match_obj or {}).get("brand_name") or "",
        "manufacturer": (clinical_info or {}).get("manufacturer") or (match_obj or {}).get("manufacturer") or "",
        "strength": (match_obj or {}).get("strength") or query_strength or "",
        "dosage_form": c_form or fallback_form,
        "is_exact_product_match": False,
        "fallback_form": fallback_form,
        "fallback_reason": "No verified product packaging image available.",
        "disclaimer": "Illustrative medicine visual – not the actual branded product.",
    }

    if not clinical_info or not clinical_info.get("external_code"):
        fallback["fallback_reason"] = "No verified DailyMed SPL record linked to this medicine."
        return fallback

    # Guard against strength mismatch between prescription and openFDA label
    q_strengths = _extract_strength_tokens(query_strength)
    c_strengths = _extract_strength_tokens(display + " " + ((match_obj or {}).get("strength") or ""))
    if q_strengths and c_strengths and not (q_strengths & c_strengths):
        fallback["fallback_reason"] = "Available label image belongs to a different strength; showing illustrative visual instead."
        return fallback

    setid = clinical_info["external_code"].strip()
    media_url = DAILYMED_SPL_MEDIA_URL.format(setid=urllib.parse.quote(setid))
    data, err = _http_get_json(media_url, timeout=timeout)
    if err or not data:
        fallback["fallback_reason"] = "DailyMed image service was temporarily unavailable."
        return fallback

    media_items = ((data.get("data") or {}).get("media") or [])
    valid_images = []
    for item in media_items:
        mime = (item.get("mime_type") or "").lower()
        name = (item.get("name") or "").strip()
        url = (item.get("url") or "").strip()
        if not mime.startswith("image/"):
            continue
        if not url.startswith("https://dailymed.nlm.nih.gov/"):
            continue
        if _NON_PRODUCT_MEDIA_RE.search(name):
            continue
        # Score packaging preference
        pref_score = 1 if _PREFERRED_MEDIA_RE.search(name) else 0
        valid_images.append((pref_score, name, url))

    if not valid_images:
        fallback["fallback_reason"] = "Only non-product images (e.g., logos or chemical diagrams) were available; showing illustrative visual."
        return fallback

    valid_images.sort(key=lambda x: (x[0], -len(x[1])), reverse=True)
    _, best_name, best_url = valid_images[0]

    return {
        "has_actual_image": True,
        "image_url": best_url,
        "image_name": best_name,
        "source_name": "DailyMed SPL Media (U.S. NLM)",
        "region": "International",
        "spl_set_id": setid,
        "brand_name": clinical_info.get("brand_name") or (match_obj or {}).get("brand_name") or "",
        "manufacturer": clinical_info.get("manufacturer") or (match_obj or {}).get("manufacturer") or "",
        "strength": (match_obj or {}).get("strength") or query_strength or "",
        "dosage_form": c_form or fallback_form,
        "is_exact_product_match": bool(not q_strengths or not c_strengths or (q_strengths & c_strengths)),
        "fallback_form": fallback_form,
        "fallback_reason": None,
        "disclaimer": "Official FDA/DailyMed label or packaging image (U.S. source; Indian brand packaging may differ).",
    }


def _make_cache_key(query_name: str, strength: str, dosage_form: str) -> str:
    payload = f"{query_name.lower().strip()}|{_extract_strength_tokens(strength)}|{_canonical_form(dosage_form)}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _read_cache(db, cache_key: str) -> dict | None:
    if db is None:
        return None
    row = db.execute(
        "SELECT result_json, fetched_at, expires_at FROM online_medicine_cache WHERE cache_key = ?",
        (cache_key,),
    ).fetchone()
    if row is None:
        return None
    try:
        exp = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        if datetime.now(timezone.utc) >= exp:
            return None
        data = json.loads(row["result_json"])
        data["cached"] = True
        data["fetched_at"] = row["fetched_at"]
        return data
    except (ValueError, json.JSONDecodeError):
        return None


def _write_cache(db, cache_key: str, query_name: str, strength: str, dosage_form: str, payload: dict) -> None:
    if db is None:
        return
    # Never cache transient API/network failures
    if payload.get("status") == "api_unavailable":
        return
    now = datetime.now(timezone.utc)
    if payload.get("status") in ("identified", "ambiguous"):
        exp = now + timedelta(days=CACHE_TTL_FOUND_DAYS)
    else:
        exp = now + timedelta(hours=CACHE_TTL_NOT_FOUND_HOURS)

    db.execute(
        """
        INSERT INTO online_medicine_cache (cache_key, query_text, strength, dosage_form, result_json, sources_json, fetched_at, expires_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(cache_key) DO UPDATE SET
            result_json = excluded.result_json,
            sources_json = excluded.sources_json,
            fetched_at = excluded.fetched_at,
            expires_at = excluded.expires_at
        """,
        (
            cache_key,
            query_name,
            strength,
            dosage_form,
            json.dumps(payload),
            json.dumps(payload.get("sources_queried", [])),
            now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            exp.strftime("%Y-%m-%dT%H:%M:%SZ"),
        ),
    )
    db.commit()


# ---------- Public Entry Point ----------

def lookup_medicine_online(
    medicine_name: str,
    strength: str = "",
    dosage_form: str = "",
    db=None,
    force_refresh: bool = False,
    timeout: float = DEFAULT_TIMEOUT_SEC,
) -> dict:
    """Look up a prescription medicine online across verified Indian & international sources.

    Returns a structured dictionary with:
    - status: "identified" | "ambiguous" | "not_found" | "api_unavailable"
    - original_query: the normalized medicine query sent
    - match: top structured medicine dict (only when status == "identified")
    - candidates: list of plausible candidates (when status == "ambiguous" or extra options)
    - clinical_info: merged official label fields (uses, side effects, precautions, etc.)
    - sources_queried: per-source status, region, error, result_count
    - cached, fetched_at, message
    """
    query_name = _normalize_query(medicine_name)
    base_result = {
        "original_query": query_name,
        "input_medicine_name": medicine_name,
        "input_strength": strength or "",
        "input_dosage_form": dosage_form or "",
        "status": "not_found",
        "match": None,
        "candidates": [],
        "clinical_info": None,
        "sources_queried": [],
        "cached": False,
        "fetched_at": _utc_now_iso(),
        "abdm_note": (
            "ABDM Drug Registry (drugregistry.abdm.gov.in) programmatic API requires "
            "registered sandbox credentials; public NRCeS BHTS FHIR API is used instead "
            "for India terminology lookup."
        ),
        "message": "",
    }

    # Reject clearly incomplete/noisy OCR tokens without sending pointless network calls
    if len(re.findall(r"[A-Za-z]", query_name)) < 3:
        base_result["message"] = (
            "Extracted medicine name is too short or incomplete for reliable online lookup. "
            "Original text preserved — please edit and retry."
        )
        # Always attach a structured product_image (even for non-identified/failed states)
        base_result["product_image"] = _resolve_product_image(
            match_obj=None,
            clinical_info=None,
            query_strength=strength,
            query_form=f"{dosage_form} {medicine_name}",
            timeout=min(timeout, 5.0),
        )
        return base_result

    cache_key = _make_cache_key(query_name, strength, dosage_form)
    if not force_refresh:
        cached = _read_cache(db, cache_key)
        if cached is not None:
            return cached

    # Query verified public APIs (privacy-safe: only normalized drug name sent)
    # Note: for combination queries containing "+", pass clean spaced text to RxNorm/NRCeS
    nrces_query = re.sub(r"\s*\+\s*", " ", query_name).strip()
    nrces_cands, nrces_meta = _query_nrces_bhts(nrces_query, timeout=timeout)
    rxnorm_cands, rxnorm_meta = _query_rxnorm(nrces_query, timeout=timeout)
    fda_cands, fda_meta = _query_openfda(query_name, timeout=timeout)

    sources_meta = [nrces_meta, rxnorm_meta, fda_meta]
    base_result["sources_queried"] = sources_meta

    all_cands = _deduplicate_candidates(nrces_cands + rxnorm_cands + fda_cands)

    # Check if every external API failed due to network/timeout/rate-limit
    error_count = sum(1 for s in sources_meta if s["status"] == "error")
    if not all_cands and error_count == len(sources_meta):
        base_result["status"] = "api_unavailable"
        base_result["product_image"] = _resolve_product_image(
            match_obj=None,
            clinical_info=None,
            query_strength=strength,
            query_form=f"{dosage_form} {medicine_name}",
            timeout=min(timeout, 5.0),
        )
        base_result["message"] = (
            "Online medicine sources are currently unreachable (network error, timeout, or rate limit). "
            "Original extracted text has been preserved."
        )
        return base_result

    if not all_cands:
        base_result["status"] = "not_found"
        base_result["product_image"] = _resolve_product_image(
            match_obj=None,
            clinical_info=None,
            query_strength=strength,
            query_form=f"{dosage_form} {medicine_name}",
            timeout=min(timeout, 5.0),
        )
        base_result["message"] = (
            f"No reliable online match found for '{query_name}'. "
            "Original extracted text preserved — please verify spelling or confirm manually."
        )
        _write_cache(db, cache_key, query_name, strength, dosage_form, base_result)
        return base_result

    # Score every candidate using multi-factor criteria
    scored = []
    for c in all_cands:
        s, reasons = _score_candidate(c, query_name, strength, dosage_form)
        item = {k: v for k, v in c.items() if not k.startswith("_")}
        item["match_score"] = s
        item["match_reasons"] = reasons
        scored.append(item)
    scored.sort(key=lambda x: x["match_score"], reverse=True)

    top = scored[0]
    if top["match_score"] < 62.0:
        base_result["status"] = "not_found"
        base_result["message"] = (
            f"No reliable online match found for '{query_name}' (closest result scored too low). "
            "Original extracted text preserved."
        )
        _write_cache(db, cache_key, query_name, strength, dosage_form, base_result)
        return base_result

    # Pick clinical label enrichment from openFDA when score is strong enough
    # Stage 2: If initial openFDA query missed (common for Indian INN names like Levosalbutamol/Paracetamol),
    # automatically chain using the standardized international generic name(s) returned by NRCeS BHTS / RxNorm!
    fda_best = next((x for x in scored if x["source_key"] == "openfda" and x["match_score"] >= 70.0), None)
    terminology_mapping = None

    top_generic = (top.get("generic_name") or "").strip()
    top_ings = [i.strip() for i in (top.get("active_ingredients") or []) if i.strip()]
    q_norm_low = re.sub(r"\s+", " ", query_name.lower()).strip()

    if top_generic and top_generic.lower() != q_norm_low and top["source_key"] in ("nrces_bhts", "rxnorm"):
        # Check if it's genuinely an international synonym/standardized form rather than a subset
        if len(top_ings) == len(re.split(r"\s*\+\s*", query_name)) or (
            "+" not in query_name and len(top_ings) == 1
        ):
            terminology_mapping = {
                "original_name": medicine_name,
                "mapped_name": top_generic,
                "source_name": top["source_name"],
                "region": top["region"],
                "explanation": (
                    f"'{medicine_name}' mapped via {top['source_name']} to standardized "
                    f"terminology '{top_generic}' for supplementary clinical lookup."
                ),
            }

    if not fda_best and top_generic and top_generic.lower() != q_norm_low:
        # Guard: for combination queries, require ALL ingredients to be present in the chained query
        is_combo_query = "+" in query_name or len(re.split(r"\s+(?:and)\s+", query_name, flags=re.I)) >= 2
        if not is_combo_query or len(top_ings) >= 2:
            chained_query = " + ".join(top_ings) if len(top_ings) >= 2 else top_generic
            supp_fda_cands, supp_fda_meta = _query_openfda(chained_query, timeout=timeout)
            supp_fda_meta["chained_from"] = top["source_name"]
            supp_fda_meta["chained_query"] = chained_query
            sources_meta.append(supp_fda_meta)
            if supp_fda_cands:
                supp_scored = []
                for sc in supp_fda_cands:
                    sv, sr = _score_candidate(sc, chained_query, strength, dosage_form)
                    item = {k: v for k, v in sc.items() if not k.startswith("_")}
                    item["match_score"] = sv
                    item["match_reasons"] = sr + [f"Matched via {top['source_name']} terminology"]
                    # Combo safety: never attach a single-ingredient label onto a combination medicine
                    if is_combo_query and len(item.get("active_ingredients") or []) < 2:
                        continue
                    supp_scored.append(item)
                supp_scored.sort(key=lambda x: x["match_score"], reverse=True)
                if supp_scored and supp_scored[0]["match_score"] >= 70.0:
                    fda_best = supp_scored[0]
                    scored.append(fda_best)

    # Extra combo safety check on initial fda_best too
    if fda_best and ("+" in query_name or len(top_ings) >= 2):
        fda_ings = fda_best.get("active_ingredients") or []
        if len(fda_ings) < 2 and len(top_ings) >= 2:
            fda_best = None

    clinical_info = None
    if fda_best:
        clinical_info = {
            "source_name": fda_best["source_name"],
            "region": fda_best["region"],
            "external_code": fda_best.get("external_code", ""),
            "generic_name": fda_best.get("generic_name", ""),
            "brand_name": fda_best.get("brand_name", ""),
            "active_ingredients": fda_best.get("active_ingredients", []),
            "route": fda_best.get("route", ""),
            "manufacturer": fda_best.get("manufacturer", ""),
            "common_uses": fda_best.get("common_uses", ""),
            "side_effects": fda_best.get("side_effects", ""),
            "precautions": fda_best.get("precautions", ""),
            "contraindications": fda_best.get("contraindications", ""),
            "drug_interactions": fda_best.get("drug_interactions", ""),
        }

    # Build honest clinical information completeness status & missing fields list
    _clinical_fields = ("common_uses", "side_effects", "precautions", "contraindications")
    if clinical_info:
        present_fields = [f for f in _clinical_fields if (clinical_info.get(f) or "").strip()]
        missing_fields = [f for f in _clinical_fields if not (clinical_info.get(f) or "").strip()]
        if len(present_fields) >= 3:
            clinical_info_status = "detailed"
        elif len(present_fields) >= 1:
            clinical_info_status = "partial"
        else:
            clinical_info_status = "unavailable"
    else:
        present_fields = []
        missing_fields = list(_clinical_fields)
        clinical_info_status = "unavailable"

    # Determine whether match is reliably identified vs. ambiguous (multiple distinct matches)
    distinct_close = []
    seen_labels = set()
    for c in scored:
        if c["match_score"] < 65.0:
            continue
        lbl = re.sub(r"\s+", " ", (c.get("display_name") or "").lower().strip())
        if lbl in seen_labels:
            continue
        seen_labels.add(lbl)
        if top["match_score"] - c["match_score"] <= 12.0:
            distinct_close.append(c)

    # Check if top strength/form matched explicitly or single ingredient exact hit
    strength_mismatch = "Different strength" in (top.get("match_reasons") or [])
    if len(distinct_close) >= 2 and (
        not strength or strength_mismatch or top["match_score"] < 88.0
    ):
        base_result["status"] = "ambiguous"
        base_result["candidates"] = distinct_close[:6]
        base_result["clinical_info"] = clinical_info
        base_result["product_image"] = _resolve_product_image(
            match_obj=None,
            clinical_info=None,
            query_strength=strength,
            query_form=f"{dosage_form} {medicine_name}",
            timeout=min(timeout, 5.0),
        )
        base_result["message"] = (
            f"Multiple possible online matches found for '{query_name}'. "
            "Please review and confirm the correct medicine."
        )
    else:
        # Merge openFDA clinical details into the identified match when available
        match_obj = dict(top)
        if clinical_info:
            for field in (
                "common_uses",
                "side_effects",
                "precautions",
                "contraindications",
                "drug_interactions",
                "manufacturer",
            ):
                if not match_obj.get(field) and clinical_info.get(field):
                    match_obj[field] = clinical_info[field]
            if not match_obj.get("active_ingredients") and clinical_info.get("active_ingredients"):
                match_obj["active_ingredients"] = clinical_info["active_ingredients"]
            if not match_obj.get("route") and clinical_info.get("route"):
                match_obj["route"] = clinical_info["route"]
        base_result["status"] = "identified"
        base_result["match"] = match_obj
        base_result["candidates"] = scored[:5]
        base_result["clinical_info"] = clinical_info
        base_result["clinical_info_status"] = clinical_info_status
        base_result["missing_fields"] = missing_fields
        base_result["terminology_mapping"] = terminology_mapping
        base_result["product_image"] = _resolve_product_image(
            match_obj=match_obj,
            clinical_info=clinical_info,
            query_strength=strength,
            query_form=dosage_form,
            timeout=min(timeout, 5.0),
        )
        info_note = {
            "detailed": "Detailed clinical information retrieved.",
            "partial": "Partial clinical information retrieved.",
            "unavailable": "Medicine identified; no additional clinical label details were available from queried sources.",
        }[clinical_info_status]
        base_result["message"] = (
            f"Identified via {match_obj['source_name']} ({match_obj['region']}). {info_note}"
        )

    _write_cache(db, cache_key, query_name, strength, dosage_form, base_result)
    return base_result
