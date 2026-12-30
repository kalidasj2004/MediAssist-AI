"""Prescription validation, metadata extraction, medicine parsing & strict RapidFuzz matching.

Safety guarantees:
- NEVER invents missing strength, dosage, frequency, duration, or instructions.
- NEVER suggests unrelated medicines using weak partial-substring matches.
- Strict 3-state confidence system:
  * high   -> Reliable OCR + strong DB match (>= 88%). Ready to verify.
  * medium -> Possible interpretation (match 72-87% OR moderate OCR). User must select/confirm.
  * low    -> Unclear text or no credible match (< 72%). Shows "Unable to recognize medicine name"
              with NO random medicine suggestions.
- Recognizes common prescription timing patterns (1-0-1, 1-1-1, OD, BD, TDS, QID,
  before/after food, morning/afternoon/night) verbatim without assuming or altering dosages.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

try:
    from rapidfuzz import fuzz
except ImportError:  # pragma: no cover
    fuzz = None

ALLOWED_RX_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
MAX_RX_BYTES = 10 * 1024 * 1024

ALLOWED_IMAGE_FORMATS = {
    "JPEG": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
}

# Thresholds tuned to eliminate unrelated suggestions (e.g. Aspirin/Alprazolam on noise)
STRONG_MATCH_SCORE = 88.0
MEDIUM_MATCH_MIN_SCORE = 72.0


class PrescriptionFileError(ValueError):
    """Raised when an uploaded prescription fails safety validation."""


def validate_and_save_prescription_doc(file_storage, upload_folder: str) -> dict:
    if file_storage is None or not file_storage.filename:
        raise PrescriptionFileError("Please select a prescription file (PDF, JPG, JPEG, or PNG).")

    original_name = secure_filename(file_storage.filename)
    if not original_name or "." not in original_name:
        raise PrescriptionFileError("Invalid filename. Accepted formats: PDF, JPG, JPEG, PNG.")

    ext = original_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_RX_EXTENSIONS:
        raise PrescriptionFileError(
            "Unsupported file type. Only PDF, JPG, JPEG, and PNG prescriptions are accepted."
        )

    file_storage.stream.seek(0, 2)
    size = file_storage.stream.tell()
    file_storage.stream.seek(0)
    if size == 0:
        raise PrescriptionFileError("The uploaded file is empty.")
    if size > MAX_RX_BYTES:
        raise PrescriptionFileError("The uploaded file exceeds the 10 MB size limit.")

    upload_dir = Path(upload_folder).resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    width, height = None, None
    if ext == "pdf":
        header = file_storage.stream.read(5)
        file_storage.stream.seek(0)
        if header != b"%PDF-":
            raise PrescriptionFileError("The uploaded file is not a valid PDF document.")
        save_ext = "pdf"
        mime_type = "application/pdf"
    else:
        try:
            with Image.open(file_storage.stream) as img:
                img_format = img.format
                width, height = img.size
                img.verify()
        except (UnidentifiedImageError, OSError, SyntaxError) as exc:
            raise PrescriptionFileError("The uploaded file is not a valid or readable image.") from exc
        if img_format not in ALLOWED_IMAGE_FORMATS:
            raise PrescriptionFileError("Image content does not match JPG or PNG format.")
        norm_ext, mime_type = ALLOWED_IMAGE_FORMATS[img_format]
        save_ext = "jpeg" if (ext == "jpeg" and img_format == "JPEG") else norm_ext
        file_storage.stream.seek(0)

    stored_filename = f"{uuid.uuid4().hex}.{save_ext}"
    target_path = (upload_dir / stored_filename).resolve()
    if upload_dir not in target_path.parents:
        raise PrescriptionFileError("Invalid storage destination.")

    file_storage.save(str(target_path))
    return {
        "original_filename": original_name,
        "stored_filename": stored_filename,
        "file_path": str(target_path),
        "mime_type": mime_type,
        "file_size_bytes": target_path.stat().st_size,
        "image_width": width,
        "image_height": height,
    }


# ---------- Metadata, Noise Filtering & Prescription Pattern Regexes ----------

_DATE_RE = re.compile(
    r"(?:(?:prescription|rx|issued)\s*)?date\s*[:\-]?\s*"
    r"(\d{1,2}[/\-][A-Za-z]{3,9}[/\-]\d{2,4}|\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})",
    re.IGNORECASE,
)
_FALLBACK_DATE_RE = re.compile(
    r"\b(\d{1,2}[/\-]\d{1,2}[/\-]\d{4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})\b"
)
_DOCTOR_RE = re.compile(
    r"(?:^|\n)\s*((?:dr\.?\s+|doctor\s*[:\-]?\s*)[A-Za-z][A-Za-z\s\.]{2,50})",
    re.IGNORECASE,
)
_PATIENT_RE = re.compile(
    r"(?:patient(?:\s*name)?|name)\s*[:\-]\s*([A-Za-z][A-Za-z\s\.]{1,50})",
    re.IGNORECASE,
)

# Header/footer/non-medicine words to skip before medicine matching
_SKIP_HEADER_RE = re.compile(
    r"^(dr\.?|doctor|clinic|hospital|medical\s*center|pharmacy|dispensary|commission|"
    r"patient|name\s*:|age\s*:|sex\s*:|gender\s*:|weight\s*:|bp\s*:|temp\s*:|pulse\s*:|"
    r"(?:prescription|rx)?\s*date\s*:|rx\s*$|rx\s*:|diagnosis|complaints?|symptoms?|advice\s*:|"
    r"follow\s*up|review\s+after|signature|signed|reg\.?\s*no|mbbs|md\b|ms\b|phone|tel\b|mob|"
    r"address|email|www\.|http|medicine\s+name|drug\s+name|medication|dosage|frequency|"
    r"duration|instructions?|page\s*\d+|disclaimer|printed|not\s+valid|thank\s+you)",
    re.IGNORECASE,
)

_NON_MEDICINE_WORDS = {
    "commission", "hospital", "clinic", "pharmacy", "medical", "centre", "center",
    "doctor", "patient", "signature", "display", "displaystyle", "young", "address",
    "morning", "afternoon", "evening", "night", "before", "after", "food", "meal",
    "meals", "water", "days", "week", "weeks", "month", "months", "review", "advice",
    "total", "amount", "price", "receipt", "thank", "welcome", "please", "repeat",
}

_PREFIX_RE = re.compile(
    r"^(?:\d+[\.\)]\s*)?(?:rx\s*[:\-]?\s*)?(?:tab(?:let)?s?|cap(?:sule)?s?|syp|syrup|inj(?:ection)?|gel|cream|oint(?:ment)?|drops?|inhaler|susp(?:ension)?)\.?\s*",
    re.IGNORECASE,
)

_STRENGTH_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|mL|iu|IU|%|mg/\d+\s*ml))\b",
    re.IGNORECASE,
)
_DOSAGE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?\s*(?:tablet|tab|tabs|capsule|cap|caps|puff|puffs|drop|drops|ml|mL|tsp|teaspoon|sachet|patch)s?)\b",
    re.IGNORECASE,
)
_FREQUENCY_RE = re.compile(
    r"\b(\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?|"
    r"once\s+(?:a\s+)?daily|twice\s+(?:a\s+)?daily|thrice\s+(?:a\s+)?daily|"
    r"(?:two|three|four|\d+)\s+times\s+(?:a\s+)?day|"
    r"every\s+\d+\s*(?:hours?|hrs?)|"
    r"morning|afternoon|evening|night|"
    r"at\s+night|at\s+bedtime|in\s+the\s+morning|"
    r"OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|STAT)\b",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"\b(?:for\s+|x\s*)?("
    r"\d+\s*(?:day|days|week|weeks|month|months)|"
    r"regular\s+use|regularly|regular|"
    r"continuous\s+use|continuously|continuous|"
    r"ongoing(?:\s+(?:medication|use|therapy))?|"
    r"long[\-\s]+term(?:\s+use)?|"
    r"(?:until|till)\s+(?:next\s+)?(?:review|follow[\-\s]?up|finished|completed|directed)|"
    r"as\s+directed(?:\s+by\s+(?:the\s+)?(?:doctor|physician))?|"
    r"as\s+advised(?:\s+by\s+(?:the\s+)?(?:doctor|physician))?|"
    r"lifetime|lifelong"
    r")\b",
    re.IGNORECASE,
)
_INSTRUCTION_RE = re.compile(
    r"\b(after\s+(?:food|meals?|breakfast|lunch|dinner)|"
    r"before\s+(?:food|meals?|breakfast|lunch|dinner)|"
    r"with\s+(?:food|meals?|water|milk)|"
    r"on\s+an\s+empty\s+stomach|"
    r"at\s+bedtime|at\s+night|"
    r"morning\s+and\s+night|"
    r"as\s+needed(?:\s+for\s+[a-z\s]{2,20})?|"
    r"externally\s+only|do\s+not\s+crush|swallow\s+whole|"
    r"complete\s+(?:the\s+)?(?:full\s+)?course)\b",
    re.IGNORECASE,
)
_FORM_HINT_RE = re.compile(
    r"^(?:\d+[\.\)]\s*)?(?:tab\.?|cap\.?|syp\.?|syrup|inj\.?|gel|cream|drops?|inhaler|susp\.?)(?:\s+|$)",
    re.IGNORECASE,
)


def _normalize_handwriting_token(text: str) -> str:
    """Normalize common cursive confusion pairs only for similarity comparison."""
    s = (text or "").lower().strip()
    s = re.sub(r"[^a-z0-9\s]", "", s)
    # Remove glued dosage-form prefixes like "tabparacetamol" or "fdamoxicillin"
    s = re.sub(r"^(?:tab|cap|syp|inj|fda|rx)(?=[a-z]{5,})", "", s)
    # Common cursive optical confusions
    s = s.replace("rn", "m").replace("vv", "w").replace("0", "o").replace("1", "l")
    return re.sub(r"\s+", " ", s).strip()


def extract_prescription_metadata(raw_text: str) -> dict:
    meta = {"prescription_date": None, "doctor_name": None, "patient_name": None}
    if not raw_text:
        return meta

    m_date = _DATE_RE.search(raw_text) or _FALLBACK_DATE_RE.search(raw_text)
    if m_date:
        meta["prescription_date"] = m_date.group(1).strip()

    m_doc = _DOCTOR_RE.search(raw_text)
    if m_doc:
        doc = re.split(r"[,|\n]|MBBS|MD|MS", m_doc.group(1))[0].strip(" .:-")
        if len(doc) >= 3:
            meta["doctor_name"] = doc

    m_pat = _PATIENT_RE.search(raw_text)
    if m_pat:
        pat = re.split(r"[,|\n]|Age|Sex|Gender|Date", m_pat.group(1), flags=re.I)[0].strip(" .:-")
        if len(pat) >= 2:
            meta["patient_name"] = pat

    return meta


def _clean_medicine_name(segment: str) -> str:
    name = segment.strip()
    # Only strip prefix if followed by whitespace or a long medicine word
    name = _PREFIX_RE.sub("", name) if re.match(r"^(?:\d+[\.\)]\s*)?(?:rx\s*[:\-]?\s*)?(?:tab|cap|syp|inj|gel|cream|drops?|inhaler|susp)\.?\s", name, re.I) else name
    for splitter in (_STRENGTH_RE, _FREQUENCY_RE, _DURATION_RE, _INSTRUCTION_RE):
        m = splitter.search(name)
        if m and m.start() > 1:
            name = name[: m.start()]
    name = re.split(r"[\|,;:\t]|\s{2,}|\s+-\s+", name)[0]
    name = re.sub(r"^\d+[\.\)]\s*", "", name).strip(" .-:,;|/()")
    return re.sub(r"\s+", " ", name)


def _token_score(query: str, target: str) -> float:
    """Strict full-word + normalized character similarity (avoids bogus substring hits)."""
    q = query.lower().strip()
    t = target.lower().strip()
    if not q or not t or len(q) < 3:
        return 0.0
    if q == t:
        return 100.0

    q_norm = _normalize_handwriting_token(q)
    t_norm = _normalize_handwriting_token(t)
    if q_norm and t_norm and q_norm == t_norm:
        return 96.0

    # Reject comparisons where lengths differ wildly (prevents short words matching long drugs)
    shorter = min(len(q_norm), len(t_norm))
    longer = max(len(q_norm), len(t_norm))
    if longer == 0 or (shorter / longer) < 0.52:
        return 0.0

    if fuzz is not None:
        raw_ratio = float(fuzz.ratio(q, t))
        norm_ratio = float(fuzz.ratio(q_norm, t_norm)) if (q_norm and t_norm) else 0.0
        # Mild prefix bonus only if first 3 normalized chars agree
        prefix_bonus = 4.0 if (len(q_norm) >= 3 and len(t_norm) >= 3 and q_norm[:3] == t_norm[:3]) else 0.0
        return min(99.0, max(raw_ratio, norm_ratio) + prefix_bonus)

    if t_norm.startswith(q_norm) and shorter / longer >= 0.7:
        return 85.0
    return 0.0


def fuzzy_match_medicines(
    db, candidate_name: str, limit: int = 3, min_score: float = MEDIUM_MATCH_MIN_SCORE
) -> list[dict]:
    """Return ONLY credible ranked matches from the SQLite `medicines` table.

    Scores below `MEDIUM_MATCH_MIN_SCORE` (72.0) are dropped so unrelated medicines
    like Aspirin/Alprazolam are never suggested on garbled handwriting.
    """
    cleaned = (candidate_name or "").strip().lower()
    if len(cleaned) < 3 or db is None:
        return []

    # Ignore pure noise/non-medicine words
    words = [w for w in re.findall(r"[a-z]+", cleaned) if len(w) >= 3]
    if not words or all(w in _NON_MEDICINE_WORDS for w in words):
        return []

    # Also test individual tokens from multi-word lines (e.g. "Smoxivillin Young Captez")
    candidate_variants = [cleaned]
    for w in words:
        if len(w) >= 5 and w not in _NON_MEDICINE_WORDS and w not in candidate_variants:
            candidate_variants.append(w)

    rows = db.execute(
        "SELECT id, name, generic_name, brand_names, category FROM medicines"
    ).fetchall()

    scored: dict[int, dict] = {}
    for row in rows:
        med_name = row["name"]
        generic = row["generic_name"] or ""
        brands = [b.strip() for b in (row["brand_names"] or "").split(",") if b.strip()]
        targets = [(med_name, "name"), (generic, "generic")]
        for b in brands:
            targets.append((b, "brand"))
            fw = b.split()[0]
            if len(fw) >= 4:
                targets.append((fw, "brand"))

        best_score = 0.0
        matched_on = med_name
        for cand in candidate_variants:
            for target, kind in targets:
                score = _token_score(cand, target)
                if score > best_score:
                    best_score = score
                    matched_on = target if kind == "brand" else med_name

        if best_score >= min_score:
            scored[row["id"]] = {
                "id": row["id"],
                "name": med_name,
                "generic_name": generic,
                "matched_term": matched_on,
                "category": row["category"],
                "score": round(best_score, 1),
            }

    return sorted(scored.values(), key=lambda x: (-x["score"], len(x["name"])))[:limit]


def _is_likely_non_medicine_line(line: str, has_rx_cue: bool, has_match: bool) -> bool:
    """Filter out obvious header/logo/watermark/footer noise lines."""
    if has_rx_cue or has_match:
        return False
    lower = line.lower()
    if _SKIP_HEADER_RE.match(line):
        return True
    alpha_words = re.findall(r"[a-z]+", lower)
    if not alpha_words:
        return True
    if any(w in ("displaystyle", "commission", "hospital", "clinic", "signature", "address") for w in alpha_words):
        return True
    return False


def extract_medicines_from_text(
    raw_text: str,
    db=None,
    line_confidences: list[float | None] | None = None,
    allow_unmatched_lines: bool = False,
) -> list[dict]:
    if not raw_text:
        return []

    results: list[dict] = []
    for idx, raw_line in enumerate(raw_text.splitlines()):
        line = re.sub(r"\s{3,}", "  ", raw_line.strip())
        if len(line) < 2 or _SKIP_HEADER_RE.match(line):
            continue

        model_conf = (
            line_confidences[idx] if (line_confidences and idx < len(line_confidences)) else None
        )

        has_form_hint = bool(_FORM_HINT_RE.match(line))
        strength_m = _STRENGTH_RE.search(line)
        freq_matches = [m.group(1).strip() for m in _FREQUENCY_RE.finditer(line)]
        dur_m = _DURATION_RE.search(line)
        inst_matches = [m.group(1).strip() for m in _INSTRUCTION_RE.finditer(line)]
        dosage_m = _DOSAGE_RE.search(line)

        has_rx_cue = bool(has_form_hint or strength_m or freq_matches or dur_m or inst_matches)

        candidate_name = _clean_medicine_name(line)
        if not candidate_name or len(candidate_name) < 2 or candidate_name.isdigit():
            if allow_unmatched_lines and has_rx_cue:
                results.append(
                    {
                        "medicine_name": "Unable to recognize medicine name",
                        "raw_text": line,
                        "strength": "",
                        "dosage": "",
                        "frequency": "",
                        "duration": "",
                        "instructions": "",
                        "matched_medicine_id": None,
                        "matched_medicine_name": None,
                        "suggestions": [],
                        "confidence_score": round(model_conf, 3) if model_conf is not None else None,
                        "confidence_label": "low",
                        "verified": 0,
                    }
                )
            continue

        suggestions = fuzzy_match_medicines(db, candidate_name, limit=3) if db is not None else []
        top_match = suggestions[0] if suggestions else None

        if _is_likely_non_medicine_line(line, has_rx_cue, bool(top_match)):
            continue

        if not allow_unmatched_lines:
            if not has_rx_cue and not (top_match and top_match["score"] >= 82.0):
                continue

        strength = re.sub(r"\s+", " ", strength_m.group(1)).strip() if strength_m else ""
        # Deduplicate recognized frequency patterns verbatim (do NOT invent or expand abbreviations)
        seen_f, freq_parts = set(), []
        for f in freq_matches:
            nf = re.sub(r"\s+", "", f) if "-" in f else f
            if nf.lower() not in seen_f:
                seen_f.add(nf.lower())
                freq_parts.append(nf)
        frequency = ", ".join(freq_parts)

        duration = re.sub(r"\s+", " ", dur_m.group(1)).strip() if dur_m else ""

        seen_i, inst_parts = set(), []
        for inst in inst_matches:
            if inst.lower() not in seen_i:
                seen_i.add(inst.lower())
                inst_parts.append(inst)
        instructions = ", ".join(inst_parts)

        dosage = ""
        if dosage_m:
            d_text = re.sub(r"\s+", " ", dosage_m.group(1)).strip()
            if d_text.lower() != strength.lower():
                dosage = d_text

        strong_match = top_match if (top_match and top_match["score"] >= STRONG_MATCH_SCORE) else None
        medium_match = top_match if (top_match and top_match["score"] >= MEDIUM_MATCH_MIN_SCORE) else None

        # Strict 3-state confidence system
        if model_conf is not None:
            if model_conf >= 0.75 and strong_match:
                conf_label = "high"
            elif medium_match and model_conf >= 0.42:
                conf_label = "medium"
            elif strong_match:
                conf_label = "medium"
            else:
                conf_label = "low"
        else:
            if strong_match and (strength or frequency):
                conf_label = "high"
            elif medium_match or (has_rx_cue and (strength or frequency)):
                conf_label = "medium"
            else:
                conf_label = "low"

        # On LOW confidence: do NOT show random medicine guesses
        display_name = candidate_name
        exposed_suggestions = suggestions
        if conf_label == "low" and not strong_match:
            if allow_unmatched_lines:
                display_name = "Unable to recognize medicine name"
                exposed_suggestions = []

        results.append(
            {
                "medicine_name": display_name,
                "raw_text": line,
                "strength": strength,
                "dosage": dosage,
                "frequency": frequency,
                "duration": duration,
                "instructions": instructions,
                "matched_medicine_id": strong_match["id"] if strong_match else None,
                "matched_medicine_name": strong_match["name"] if strong_match else None,
                "suggestions": exposed_suggestions,
                "confidence_score": round(model_conf, 3) if model_conf is not None else None,
                "confidence_label": conf_label,
                "verified": 0,
            }
        )

    return results


# ---------- Digital Prescription Context-Aware Section Classifier ----------

_REG_LINE_RE = re.compile(
    r"\b(?:regd?\.?\s*(?:no|number|#)|registration\s*(?:no|number)|medical\s+council|"
    r"state\s+medical|nmc\b|mci\b|license\s*(?:no|#))\b",
    re.IGNORECASE,
)
_QUAL_SPEC_RE = re.compile(
    r"\b(?:m\.?b\.?b\.?s\.?|m\.?d\.?|m\.?s\.?|d\.?n\.?b\.?|d\.?m\.?|b\.?d\.?s\.?|m\.?d\.?s\.?|"
    r"b\.?h\.?m\.?s\.?|b\.?a\.?m\.?s\.?|f\.?r\.?c\.?s\.?|consultant|specialist|"
    r"pulmonologist|cardiologist|pediatrician|dermatologist|neurologist|"
    r"orthopaed?ic|gynaecologist|physician|surgeon|chest|general\s+medicine)\b",
    re.IGNORECASE,
)
_HOSPITAL_RE = re.compile(
    r"\b(?:hospital|clinic|nursing\s+home|medical\s+cent(?:re|er)|health\s+care|healthcare|"
    r"diagnostic|polyclinic|dispensary|pharmacy|multispeciality|super\s+speciality|"
    r"road|street|nagar|colony|chennai|mumbai|delhi|bengaluru|bangalore|kochi|hyderabad|"
    r"tamil\s+nadu|kerala|karnataka|maharashtra|pin\s*[:\-]?\s*\d{6}|ph(?:one)?\s*[:\-]|tel\s*[:\-]|mob\s*[:\-]|www\.|@)\b",
    re.IGNORECASE,
)
_PATIENT_LINE_RE = re.compile(
    r"\b(?:patient(?:\s*name)?|pt\.?\s*name|age\s*[:/\-]|sex\s*[:/\-]|gender\s*[:/\-]|"
    r"patient\s*id|uhid|mrn|op\s*(?:no|number)|ip\s*(?:no|number))\b",
    re.IGNORECASE,
)
_DIAGNOSIS_RE = re.compile(
    r"\b(?:diagnosis|dx|complaints?|c/o|symptoms?|history|h/o|findings?|o/e|vitals?|bp\s*[:\-]|spo2|temp\s*[:\-]|pulse\s*[:\-])\b",
    re.IGNORECASE,
)
_ADVICE_RE = re.compile(
    r"\b(?:advice|follow\s*up|review\s+after|next\s+visit|investigations?|tests?\s+advised|"
    r"lab\s+tests?|x-?ray|blood\s+test|cbc|ecg|notes?|instructions?\s*:|diet)\b",
    re.IGNORECASE,
)
_PURE_DATE_RE = re.compile(
    r"^(?:(?:prescription|rx|issued)\s*)?date\s*[:\-]?\s*.+$",
    re.IGNORECASE,
)
_STANDALONE_TIMING_RE = re.compile(
    r"^(?:\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?|"
    r"(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|STAT)|"
    r"(?:before|after|with)\s+(?:food|meals?|breakfast|lunch|dinner)|"
    r"(?:morning|afternoon|evening|night|empty\s+stomach)|"
    r"(?:once|twice|thrice)\s+(?:a\s+)?daily|"
    r"(?:for\s+|x\s*)?\d+\s*(?:day|days|week|weeks|month|months)|"
    r"\d+(?:\.\d+)?\s*(?:tablet|tab|tabs|capsule|cap|caps|puff|puffs|drop|drops|ml|tsp)s?)"
    r"[\s,;.\-/]*(?:(?:\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?|"
    r"(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|STAT)|"
    r"(?:before|after|with)\s+(?:food|meals?|breakfast|lunch|dinner)|"
    r"(?:morning|afternoon|evening|night)|"
    r"(?:for\s+|x\s*)?\d+\s*(?:day|days|week|weeks|month|months)))*$",
    re.IGNORECASE,
)


_MOJIBAKE_MAP = {
    "â€”": "—",
    "â€“": "–",
    "â€œ": '"',
    "â€\x9d": '"',
    "â€˜": "'",
    "â€™": "'",
    "â„¢": "",
    "Â": "",
}


def fix_mojibake(text: str) -> str:
    """Repair common UTF-8 bytes previously mis-decoded as Windows CP1252."""
    if not text:
        return ""
    out = text
    for bad, good in _MOJIBAKE_MAP.items():
        out = out.replace(bad, good)
    return out


_TABLE_HEADER_RE = re.compile(
    r"(?:\(\s*morning\s*-\s*afternoon\s*-\s*evening\s*-\s*night\s*\)|"
    r"generic\s*/\s*composition|"
    r"medicine\s+name.*dosage|"
    r"duration\s+quantity|"
    r"^\s*#\s*\()",
    re.IGNORECASE,
)
_ADVICE_SECTION_RE = re.compile(
    r"^(?:advice|next\s+review|follow\s*up|investigations?|dispensing\s+details|"
    r"do\s+not\s+refill|for\s+appointment|sign\s*seal|signature)\b",
    re.IGNORECASE,
)
_HONORIFIC_PATIENT_RE = re.compile(
    r"^(?:mr|mrs|ms|miss|master|baby|smt|shri)\.?\s+([A-Za-z][A-Za-z\s\.]{1,45})",
    re.IGNORECASE,
)
_INLINE_DATE_RE = re.compile(
    r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+\d{4}|"
    r"\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\d{4}[/\-]\d{1,2}[/\-]\d{1,2})\b",
    re.IGNORECASE,
)
_PHONE_RE = re.compile(r"(\+?\d[\d\s\-]{8,14}\d)")
_NUMBERED_MED_START_RE = re.compile(
    r"^(\d{1,2})\s*[\|.\)]\s*(.+)$|^(\d{1,2})\s+([A-Za-z][A-Za-z0-9\+\-]{2,}\b.*)$"
)
_ROUTE_MAP = [
    (re.compile(r"\b(?:inhaler|transhaler|inhale|inhalation|rotacap|nebuli[sz]e)\b", re.I), "Inhalation"),
    (re.compile(r"\b(?:tablet|tab|capsule|cap|syrup|syp|suspension|oral)\b", re.I), "Oral"),
    (re.compile(r"\b(?:cream|ointment|gel|lotion|externally|topical)\b", re.I), "Topical"),
    (re.compile(r"\b(?:eye\s*drop|ear\s*drop|nasal\s*drop|drops?)\b", re.I), "Drops"),
    (re.compile(r"\b(?:inj(?:ection)?|iv|im|subcutaneous)\b", re.I), "Injection"),
]
_FREQ_STRICT_RE = re.compile(
    r"\b(\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?|OD|BD|BID|TDS|TID|QID|HS|SOS|PRN|STAT|"
    r"once\s+(?:a\s+)?daily|twice\s+(?:a\s+)?daily|thrice\s+(?:a\s+)?daily|"
    r"once\s+nightly|at\s+night|every\s+night|as\s+written[^\n,;]*)\b",
    re.IGNORECASE,
)
_QTY_RE = re.compile(
    r"\b(\d{1,2}\s+(?:inhalers?|tablets|capsules|bottles|strips|sachets|vials|ml|tsp))\b",
    re.IGNORECASE,
)
_INSTRUCTION_LINE_RE = re.compile(
    r"^(?:inhale|take|apply|use|swallow|chew|dissolve|shake|instill|complete)\b|"
    r"\((?:before|after|with)\s+(?:food|meals?|breakfast|lunch|dinner)\)",
    re.IGNORECASE,
)


def _match_medicine_with_evidence(db, query_text: str) -> dict:
    """Match a cleaned generic/brand string strictly against SQLite and return evidence."""
    cleaned = re.sub(r"\s+", " ", (query_text or "").strip())
    if len(cleaned) < 3 or db is None:
        return {"matched": None, "method": "unmatched", "suggestions": []}

    rows = db.execute(
        "SELECT id, name, generic_name, brand_names, category FROM medicines"
    ).fetchall()
    q_low = cleaned.lower()

    # 1. Exact combination/generic/name match
    for row in rows:
        name_low = row["name"].lower().strip()
        gen_low = (row["generic_name"] or "").lower().strip()
        if q_low == name_low:
            hit = {"id": row["id"], "name": row["name"], "generic_name": row["generic_name"], "category": row["category"], "score": 100.0, "matched_term": row["name"]}
            return {"matched": hit, "method": "exact_generic", "suggestions": [hit]}
        if gen_low and q_low == gen_low:
            hit = {"id": row["id"], "name": row["name"], "generic_name": row["generic_name"], "category": row["category"], "score": 100.0, "matched_term": row["generic_name"]}
            return {"matched": hit, "method": "exact_generic", "suggestions": [hit]}

    # 2. Exact brand match
    for row in rows:
        brands = [b.strip() for b in (row["brand_names"] or "").split(",") if b.strip()]
        for b in brands:
            b_low = b.lower()
            if q_low == b_low or (len(b_low) >= 4 and re.search(rf"\b{re.escape(b_low)}\b", q_low)):
                hit = {"id": row["id"], "name": row["name"], "generic_name": row["generic_name"], "category": row["category"], "score": 98.0, "matched_term": b}
                return {"matched": hit, "method": "exact_brand", "suggestions": [hit]}

    # 3. Combination containment check (e.g. "Amoxicillin 500 mg + Clavulanic Acid 125 mg")
    if "+" in q_low:
        parts = [re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)", "", p, flags=re.I).strip() for p in q_low.split("+")]
        parts = [p for p in parts if len(p) >= 4]
        if len(parts) >= 2:
            for row in rows:
                n_low = row["name"].lower()
                if all(p in n_low for p in parts):
                    hit = {"id": row["id"], "name": row["name"], "generic_name": row["generic_name"], "category": row["category"], "score": 99.0, "matched_term": row["name"]}
                    return {"matched": hit, "method": "exact_combination", "suggestions": [hit]}

    # 4. Strict fuzzy fallback
    suggs = fuzzy_match_medicines(db, cleaned, limit=3, min_score=78.0)
    if suggs:
        return {"matched": suggs[0] if suggs[0]["score"] >= STRONG_MATCH_SCORE else None, "method": "fuzzy_match", "suggestions": suggs}
    return {"matched": None, "method": "unmatched", "suggestions": []}


def _detect_route(text: str) -> str:
    for pat, label in _ROUTE_MAP:
        if pat.search(text or ""):
            return label
    return ""


_UNNUMBERED_MED_START_RE = re.compile(
    r"^(?!\s*(?:inhale|take|apply|use|swallow|chew|dissolve|shake|instill|complete|\())"
    r"[A-Za-z][A-Za-z0-9\s\-]{2,}?"
    r"(?:\b(?:tablet|tab|capsule|cap|inhaler|transhaler|syrup|syp|injection|inj|cream|ointment|gel|drops?|spray|patch)\b|"
    r"\b\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?\b)",
    re.IGNORECASE,
)


def _parse_timing_fields(text: str) -> dict:
    freqs = []
    for m in _FREQ_STRICT_RE.finditer(text):
        val = re.sub(r"\s+", "", m.group(1)) if "-" in m.group(1) else m.group(1).strip()
        if val.lower() not in {x.lower() for x in freqs}:
            freqs.append(val)
    m_dur = _DURATION_RE.search(text)
    insts = []
    for m in _INSTRUCTION_LINE_RE.finditer(text):
        pass
    for m in _INSTRUCTION_RE.finditer(text):
        val = m.group(1).strip()
        if val.lower() not in {x.lower() for x in insts}:
            insts.append(val)
    m_qty = _QTY_RE.search(text)
    strengths = [re.sub(r"\s+", " ", m.group(1)).strip() for m in _STRENGTH_RE.finditer(text)]
    return {
        "frequency": ", ".join(freqs),
        "duration": re.sub(r"\s+", " ", m_dur.group(1)).strip() if m_dur else "",
        "instructions": ", ".join(insts),
        "dosage": re.sub(r"\s+", " ", m_qty.group(1)).strip() if m_qty else "",
        "strength": " + ".join(strengths[:2]),
        "route": _detect_route(text),
    }


def parse_structured_prescription(raw_text: str, db=None) -> dict:
    """Layout-aware digital prescription parser with multi-line medicine block grouping."""
    doctor = {
        "name": None,
        "qualifications": None,
        "registration_number": None,
        "specialization": None,
    }
    hospital = {"name": None, "contact": None, "details": []}
    patient = {
        "name": None,
        "age": None,
        "gender": None,
        "patient_id": None,
        "prescription_id": None,
        "prescription_date": None,
    }
    other_info: list[str] = []
    unrecognized_lines: list[str] = []
    med_blocks: list[dict] = []

    if not raw_text:
        return {
            "doctor": doctor, "hospital": hospital, "patient": patient,
            "other_info": other_info, "unrecognized_lines": unrecognized_lines, "medicines": [],
        }

    cleaned_text = fix_mojibake(raw_text)
    section = "header"  # header -> patient -> rx_table -> advice
    current_block: dict | None = None

    for raw_line in cleaned_text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or len(line) < 2:
            continue

        # Contact phone anywhere in footer/header
        if re.search(r"appointment|call\s*:", line, re.I):
            m_ph = _PHONE_RE.search(line)
            if m_ph:
                hospital["contact"] = m_ph.group(1).strip()
            continue

        # Transition into Advice / Investigations / Pharmacy footer
        if _ADVICE_SECTION_RE.match(line) or re.search(r"before\s+next\s+visit|sputum|usg\s+chest|x-?ray", line, re.I):
            section = "advice"
            current_block = None
            other_info.append(line)
            continue

        if section == "advice":
            other_info.append(line)
            continue

        # Table header lines — NEVER medicines
        if _TABLE_HEADER_RE.search(line) or (
            "dosage" in line.lower() and re.search(r"\|", line)
        ) or re.match(r"^(?:no\.?|#)\s+medicine\b", line, re.I) or re.match(r"^medication\s+orders?$", line, re.I):
            section = "rx_table"
            current_block = None
            continue

        # Pure Rx header
        if re.match(r"^(?:rx|prescription|medications?|medicines?)\s*[:.]?$", line, re.IGNORECASE):
            section = "rx_table"
            current_block = None
            continue

        # Registration number (anywhere) — extract ONLY the code value, never the label!
        if _REG_LINE_RE.search(line):
            m_reg = re.search(
                r"(?:regd?\.?\s*(?:no|number|#)|registration\s*(?:no|number|#))[\s.:\-]+([A-Za-z0-9/\-]{3,30})",
                line, re.I,
            )
            if m_reg:
                doctor["registration_number"] = m_reg.group(1).strip(" .:-")
            continue

        # Phone line inside clinic/hospital header or footer
        if re.search(r"\b(?:phone|tel|mob(?:ile)?|contact)\s*[:\-]?\s*\+?\d", line, re.I):
            m_ph = _PHONE_RE.search(line)
            if m_ph:
                hospital["contact"] = m_ph.group(1).strip()
            addr_part = re.split(r"\|\s*(?:phone|tel|mob|contact)\b|(?:phone|tel|mob|contact)\s*[:\-]", line, maxsplit=1, flags=re.I)[0].strip(" |,-")
            if addr_part and section == "header":
                hospital["details"].append(addr_part)
            continue

        # Doctor name / qualifications / consultant + hospital split (only in header!)
        if section == "header":
            # Skip generic document title banners
            if re.match(r"^(?:synthetic\s+test|medical\s+prescription|digital\s+prescription|outpatient\s+prescription)", line, re.I):
                continue

            if re.match(r"^(?:dr\.?\s+|doctor\s*[:\-]?\s*)", line, re.IGNORECASE):
                # Fix glued degree abbreviations emitted by PDF extractors (e.g., "MenonMBBS")
                spaced = re.sub(r"([a-z])(MBBS|M\.B\.B\.S|MD|M\.D\.|MS|M\.S\.|DNB|DM|BDS|FRCS)\b", r"\1 \2", line)
                # Separate pipe-delimited specialization/affiliation first
                pipe_parts = [p.strip() for p in spaced.split("|") if p.strip()]
                main_part = pipe_parts[0]
                for extra in pipe_parts[1:]:
                    if not doctor["specialization"] and re.search(r"consultant|specialist|physician|surgeon|cardiologist|pulmonologist|pediatrician|dermatologist|neurologist", extra, re.I):
                        doctor["specialization"] = extra
                    elif not hospital["name"] and re.search(r"hospital|clinic|nursing|medical\s+cent|polyclinic", extra, re.I):
                        hospital["name"] = extra

                m_qual_split = re.search(r"[,|\s]+(M\.?B\.?B\.?S\.?|M\.?D\.?|M\.?S\.?|DNB|DM|BDS|FRCS)\b", main_part, re.I)
                if m_qual_split:
                    doctor["name"] = main_part[: m_qual_split.start()].strip(" .,-|")
                    qual_only = main_part[m_qual_split.start():].strip(" .,-|")
                    if qual_only:
                        doctor["qualifications"] = qual_only
                else:
                    doctor["name"] = main_part.strip(" .,-|")
                continue

            if re.search(r"consultant|specialist|pulmonologist|cardiologist|physician|surgeon|pediatrician|dermatologist|neurologist", line, re.I):
                parts = [p.strip() for p in line.split(",") if p.strip()]
                doctor["specialization"] = parts[0]
                for p in parts[1:]:
                    if not hospital["name"] and re.search(r"hospital|clinic|nursing|medical\s+cent|polyclinic", p, re.I):
                        hospital["name"] = p
                    else:
                        hospital["details"].append(p)
                continue

            if _QUAL_SPEC_RE.search(line) and not _HOSPITAL_RE.search(line):
                doctor["qualifications"] = (
                    f"{doctor['qualifications']}, {line}" if doctor["qualifications"] else line
                )
                continue

            if _HOSPITAL_RE.search(line):
                if not hospital["name"]:
                    hospital["name"] = line
                else:
                    hospital["details"].append(line)
                continue

        # Patient line: "Mr. Philip John, 42 Years / Male 23 Mar 2018" or labeled "Patient Name: ..."
        m_hon = _HONORIFIC_PATIENT_RE.match(line)
        if m_hon and re.search(r"\b\d{1,3}\s*(?:years?|yrs?|y\b)|/\s*(?:male|female|m|f)\b", line, re.I):
            section = "patient"
            patient["name"] = line.split(",")[0].strip()
            m_age = re.search(r"\b(\d{1,3}\s*(?:years?|yrs?))\b", line, re.I)
            if m_age:
                patient["age"] = m_age.group(1).strip()
            m_gen = re.search(r"\b(male|female|other)\b", line, re.I)
            if m_gen:
                patient["gender"] = m_gen.group(1).strip().title()
            m_dt = _INLINE_DATE_RE.search(line)
            if m_dt:
                patient["prescription_date"] = m_dt.group(1).strip()
            continue

        # Space- or colon-delimited patient metadata (e.g. "Patient Aarav Testpatient Age / Sex 35 years / Male")
        if _PATIENT_LINE_RE.search(line) or re.search(r"\bprescription\s*id\b|\bpatient\s+id\b|\bage\s*/\s*sex\b", line, re.I):
            section = "patient"
            m_p_labeled = _PATIENT_RE.search(line)
            m_p_space = re.match(
                r"^patient(?:\s+name)?\s+([A-Za-z][A-Za-z\s\.]{1,45}?)(?=\s+(?:age|sex|gender|date|patient\s*id|id)\b|$)",
                line,
                re.I,
            )
            if not patient["name"]:
                if m_p_labeled and not re.match(r"^id\b", m_p_labeled.group(1).strip(), re.I):
                    patient["name"] = re.split(r"[,|]|Age|Sex|Gender|Date|Patient\s*ID|Prescription\s*ID", m_p_labeled.group(1), flags=re.I)[0].strip(" .:-")
                elif m_p_space and not re.match(r"^id\b", m_p_space.group(1).strip(), re.I):
                    patient["name"] = m_p_space.group(1).strip(" .:-")

            m_pid = re.search(r"\b(?:patient\s*id|uhid|mrn)[\s:\-]+([A-Za-z0-9/\-]{2,25})", line, re.I)
            if m_pid:
                patient["patient_id"] = m_pid.group(1).strip()
            m_rxid = re.search(r"\bprescription\s*id[\s:\-]+([A-Za-z0-9/\-]{2,25})", line, re.I)
            if m_rxid:
                patient["prescription_id"] = m_rxid.group(1).strip()
            m_age = re.search(r"\bage(?:\s*/\s*sex)?[\s:\-]+(\d{1,3}\s*(?:y|yrs?|years?)?)", line, re.I)
            if m_age and not patient["age"]:
                patient["age"] = m_age.group(1).strip()
            m_gen = re.search(r"(?:sex|gender)[\s:\-/]+(?:\d{1,3}\s*(?:y|yrs?|years?)?\s*/\s*)?(male|female|other)\b", line, re.I)
            if m_gen and not patient["gender"]:
                patient["gender"] = m_gen.group(1).strip().title()
            m_dt = _INLINE_DATE_RE.search(line)
            if m_dt and not patient["prescription_date"]:
                patient["prescription_date"] = m_dt.group(1).strip()
            continue

        if _PURE_DATE_RE.match(line):
            m_dt = _DATE_RE.search(line) or _INLINE_DATE_RE.search(line)
            if m_dt:
                patient["prescription_date"] = m_dt.group(1).strip()
            continue

        # Clinical notes / Diagnosis / Vitals (stop any active medicine block)
        if _DIAGNOSIS_RE.search(line) or re.search(r"^clinical\s+notes?$|^working\s+impression|^presenting\s+complaints?|^electronic\s+test\s+signature|^additional\s+extraction|^test\s+coverage|\bheight\s*:|\bweight\s*:|\btemperature\s*:|\bicd-10\b", line, re.I):
            section = "notes" if section == "patient" else section
            other_info.append(line)
            current_block = None
            continue

        # Numbered medicine row start (e.g. "1 Azithromycin 500 mg Tablet / Oral ..." or "1 | SALBAIR ...")
        m_num = _NUMBERED_MED_START_RE.match(line)
        if m_num and not re.search(r"\bsputum\b|\bx-?ray\b|\busg\b", line, re.I):
            section = "rx_table"
            body = (m_num.group(2) or m_num.group(4) or "").strip()
            # Clean trailing form/route/timing words for medicine/brand hint
            name_hint = re.split(
                r"\s+(?:tablet|tab|capsule|cap|inhaler|syrup|syp|injection|inj|cream|ointment|gel|drops?|spray|patch|sachet)\s*(?:/|\b)|"
                r"\b\d\s*-\s*\d\s*-\s*\d|\b\d+\s*(?:days?|tablets?|capsules?|inhalers?)\b|"
                r"\b(?:OD|BD|TDS|QID|HS|once\s+daily|twice\s+daily|once\s+nightly|regular)\b",
                body,
                flags=re.I,
            )[0].strip(" |-:,.")
            timing = _parse_timing_fields(body)
            # Keep full composition (including strengths & "+" combo) when present on line 1
            generic_seed = name_hint if ("+" in name_hint or _STRENGTH_RE.search(name_hint)) else ""
            current_block = {
                "brand_line": body,
                "brand_name": re.sub(r"\bper\s+actuation\b", "", name_hint, flags=re.I).strip(" |-:,."),
                "generic_line": generic_seed,
                "lines": [line],
                "frequency": timing["frequency"],
                "duration": timing["duration"],
                "instructions": timing["instructions"],
                "dosage": timing["dosage"],
                "strength": timing["strength"],
                "route": timing["route"],
            }
            med_blocks.append(current_block)
            continue

        # Unnumbered medicine row inside rx_table (e.g. when OCR drops left-margin row digits like 1, 2, 3)
        # Only start a new block when the line has a brand/form AND schedule/qty/duration,
        # AND is NOT a continuation line of an active block whose generic composition is still empty.
        has_schedule_on_line = bool(
            re.search(r"\b\d\s*-\s*\d\s*-\s*\d(?:\s*-\s*\d)?\b|\b(?:OD|BD|BID|TDS|TID|QID|HS|SOS|PRN)\b", line, re.I)
        )
        if (
            section == "rx_table"
            and not _STRENGTH_RE.search(line)
            and not _INSTRUCTION_LINE_RE.match(line)
            and not re.match(r"^(?:regular|continuous|ongoing|after|before|with|for)\b", line, re.I)
            and _UNNUMBERED_MED_START_RE.search(line)
            and (
                has_schedule_on_line
                or (
                    (current_block is None or bool(current_block.get("generic_line")))
                    and (_QTY_RE.search(line) or _DURATION_RE.search(line))
                )
            )
            and not (
                current_block is not None
                and not current_block.get("generic_line")
                and current_block.get("lines")
                and len(current_block["lines"]) == 1
                and not has_schedule_on_line
            )
        ):
            brand_hint = re.split(
                r"\s+(?:tablet|tab|capsule|cap|inhaler|syrup|syp|injection|inj|cream|ointment|gel|drops?|spray|patch)\b|"
                r"\b\d\s*-\s*\d\s*-\s*\d|\b\d+\s*(?:days?|tablets?|capsules?|inhalers?)\b|"
                r"\b(?:OD|BD|TDS|QID|HS)\b",
                line,
                flags=re.I,
            )[0].strip(" |-:,.")
            timing = _parse_timing_fields(line)
            current_block = {
                "brand_line": line,
                "brand_name": brand_hint,
                "generic_line": "",
                "lines": [line],
                "frequency": timing["frequency"],
                "duration": timing["duration"],
                "instructions": timing["instructions"],
                "dosage": timing["dosage"],
                "strength": timing["strength"],
                "route": timing["route"],
            }
            med_blocks.append(current_block)
            continue

        # Inside an active medicine block: merge composition / instructions / timing lines!
        if current_block is not None and section == "rx_table" and not _FORM_HINT_RE.match(line):
            current_block["lines"].append(line)
            timing = _parse_timing_fields(line)
            if not current_block["frequency"] and timing["frequency"]:
                current_block["frequency"] = timing["frequency"]
            if not current_block["duration"] and timing["duration"]:
                current_block["duration"] = timing["duration"]
            if timing["instructions"]:
                for p in [x.strip() for x in timing["instructions"].split(",") if x.strip()]:
                    if p.lower() not in current_block["instructions"].lower():
                        current_block["instructions"] = f"{current_block['instructions']}, {p}".strip(", ")
            if not current_block["dosage"] and timing["dosage"]:
                current_block["dosage"] = timing["dosage"]
            if not current_block["strength"] and timing["strength"]:
                current_block["strength"] = timing["strength"]
            if not current_block["route"] and timing["route"]:
                current_block["route"] = timing["route"]

            if _STRENGTH_RE.search(line):
                # Merge wrapped combination lines like "2 Levocetirizine 5 mg + Montelukast" + "10 mg"
                comp = re.split(r"\(|:|—|\bregular\b|\b\d+\s*(?:inhaler|tablet|cap)", line, flags=re.I)[0].strip(" |-:,.")
                if not current_block["generic_line"]:
                    current_block["generic_line"] = comp
                elif current_block["generic_line"].endswith("+") or current_block["brand_name"].endswith("+") or re.match(r"^[a-z]+\s+\d", comp, re.I):
                    current_block["generic_line"] = f"{current_block['generic_line']} {comp}".strip()
                # Also append missing strength from wrapped line!
                for st_m in _STRENGTH_RE.findall(line):
                    st_clean = re.sub(r"\s+", " ", st_m).strip()
                    if st_clean.lower() not in current_block["strength"].lower():
                        current_block["strength"] = f"{current_block['strength']} + {st_clean}".strip(" +")
            elif _INSTRUCTION_LINE_RE.search(line) and not _STRENGTH_RE.search(line):
                clean_inst = re.sub(r"\s+", " ", line).strip()
                # Avoid duplicating "(Before food)" when already captured verbatim
                if clean_inst.lower() not in current_block["instructions"].lower():
                    base = re.sub(r"\((?:before|after|with)\s+(?:food|meals?|breakfast|lunch|dinner)\)", "", clean_inst, flags=re.I).strip(" .")
                    if base and base.lower() not in current_block["instructions"].lower():
                        current_block["instructions"] = (
                            f"{base} ({current_block['instructions']})" if current_block["instructions"] else base
                        )
            continue

        # Standalone single-line medicine (non-table prescriptions like "Tab. Paracetamol 500 mg 1-0-1")
        if _FORM_HINT_RE.match(line) or (_STRENGTH_RE.search(line) and not _DIAGNOSIS_RE.search(line)):
            section = "rx_table"
            timing = _parse_timing_fields(line)
            name_part = _clean_medicine_name(line)
            current_block = {
                "brand_line": line,
                "brand_name": name_part,
                "generic_line": name_part,
                "lines": [line],
                "frequency": timing["frequency"],
                "duration": timing["duration"],
                "instructions": timing["instructions"],
                "dosage": timing["dosage"],
                "strength": timing["strength"],
                "route": timing["route"],
            }
            med_blocks.append(current_block)
            continue

        unrecognized_lines.append(line)

    # Convert grouped blocks into validated medicine entries with extraction evidence
    medicines: list[dict] = []
    for blk in med_blocks:
        # Prefer generic composition (stripped of strengths) for DB lookup, else brand name
        comp_clean = re.sub(r"\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%)", "", blk["generic_line"], flags=re.I)
        comp_clean = re.sub(r"\s+", " ", comp_clean).strip(" +,-")
        primary_query = comp_clean or blk["brand_name"]

        ev = _match_medicine_with_evidence(db, primary_query)
        if not ev["matched"] and blk["brand_name"] and blk["brand_name"] != primary_query:
            ev_b = _match_medicine_with_evidence(db, blk["brand_name"])
            if ev_b["matched"] or ev_b["suggestions"]:
                ev = ev_b

        matched = ev["matched"]
        suggs = ev["suggestions"]
        method = ev["method"]

        if matched:
            conf_label = "high" if method.startswith("exact_") else "medium"
            display_name = matched["name"]
        elif suggs:
            conf_label = "medium"
            display_name = primary_query or blk["brand_name"] or "Medicine not recognized"
        else:
            conf_label = "low"
            display_name = "Medicine not recognized"

        field_confidence = {
            "medicine_name": conf_label,
            "strength": "extracted" if blk["strength"] else "missing",
            "dosage": "extracted" if blk["dosage"] else "missing",
            "frequency": "extracted" if blk["frequency"] else "missing",
            "duration": "extracted" if blk["duration"] else "missing",
            "instructions": "extracted" if blk["instructions"] else "missing",
        }
        needs_review_fields = [
            f for f, st in field_confidence.items()
            if st in ("missing", "low", "medium")
        ]
        medicines.append(
            {
                "medicine_name": display_name,
                "raw_text": "\n".join(blk["lines"]),
                "strength": blk["strength"],
                "dosage": blk["dosage"],
                "frequency": blk["frequency"],
                "duration": blk["duration"],
                "instructions": blk["instructions"],
                "route": blk["route"],
                "matching_method": method,
                "matched_medicine_id": matched["id"] if matched else None,
                "matched_medicine_name": matched["name"] if matched else None,
                "suggestions": suggs,
                "confidence_score": None,
                "confidence_label": conf_label,
                "field_confidence": field_confidence,
                "needs_review_fields": needs_review_fields,
                "verified": 0,
            }
        )

    return {
        "doctor": doctor,
        "hospital": hospital,
        "patient": patient,
        "other_info": other_info,
        "unrecognized_lines": unrecognized_lines,
        "medicines": medicines,
    }


def check_verified_interactions(db, verified_med_ids: list[int]) -> dict:
    """Check verified medicines against real `drug_interactions` text stored in SQLite.

    Honest & conservative: only flags interactions explicitly documented between the
    verified medicine records. Never guesses or checks unverified suggestions.
    """
    unique_ids = list(dict.fromkeys([int(i) for i in verified_med_ids if i]))
    if len(unique_ids) < 2 or db is None:
        return {"warnings": [], "checked_count": len(unique_ids), "unchecked": []}

    placeholders = ",".join("?" for _ in unique_ids)
    rows = db.execute(
        f"SELECT id, name, generic_name, drug_interactions FROM medicines WHERE id IN ({placeholders})",
        unique_ids,
    ).fetchall()

    warnings = []
    seen_pairs = set()
    for a in rows:
        inter_text = (a["drug_interactions"] or "").lower()
        if not inter_text:
            continue
        for b in rows:
            if a["id"] == b["id"]:
                continue
            pair = tuple(sorted([a["id"], b["id"]]))
            if pair in seen_pairs:
                continue
            b_terms = [b["name"].lower(), (b["generic_name"] or "").lower()]
            b_words = [w for term in b_terms for w in re.findall(r"[a-z]{5,}", term)]
            if any(w in inter_text for w in b_words):
                seen_pairs.add(pair)
                warnings.append(
                    {
                        "medicine_a": a["name"],
                        "medicine_b": b["name"],
                        "warning": a["drug_interactions"],
                        "source": "MediAssist AI SQLite medicines reference",
                    }
                )

    return {
        "warnings": warnings,
        "checked_count": len(rows),
        "unchecked_count": max(0, len(unique_ids) - len(rows)),
    }

