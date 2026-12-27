"""Complete Prescription Module API: Digital, Handwritten (TrOCR), Classifier & Re-parse."""

import json
from io import BytesIO
from pathlib import Path
from flask import Blueprint, current_app, jsonify, request, send_file, session

from app.database import get_db, log_activity
from app.services.file_service import (
    FileValidationError,
    remove_stored_file,
    validate_and_save_image,
)
from app.services.handwriting_service import (
    get_htr_capabilities,
    recognize_handwritten_prescription,
)
from app.services.ocr_service import extract_text_local, get_ocr_capabilities
from app.services.prescription_classifier import classify_prescription_document
from app.services.prescription_extractor import (
    PrescriptionFileError,
    check_verified_interactions,
    extract_medicines_from_text,
    extract_prescription_metadata,
    fix_mojibake,
    fuzzy_match_medicines,
    parse_structured_prescription,
    validate_and_save_prescription_doc,
)
from app.services.report_extractor import extract_document_text
from app.utils.auth_decorators import login_required

prescriptions_bp = Blueprint("prescriptions", __name__, url_prefix="/api/prescriptions")


def _serialize_medicine_row(row, db=None) -> dict:
    suggestions = []
    if row["suggestions_json"]:
        try:
            suggestions = json.loads(row["suggestions_json"])
        except (TypeError, json.JSONDecodeError):
            suggestions = []

    raw_label = (row["confidence_label"] or "medium").lower()
    if raw_label == "uncertain":
        norm_label = "medium"
    elif raw_label == "unrecognized":
        norm_label = "low"
    else:
        norm_label = raw_label

    med_info = None
    is_reliable = bool(row["verified"]) or norm_label == "high"
    if db is not None and row["matched_medicine_id"] and is_reliable:
        m_row = db.execute(
            """
            SELECT id, name, generic_name, category, general_purpose,
                   common_uses, mechanism_of_action, side_effects,
                   precautions, contraindications, drug_interactions
            FROM medicines WHERE id = ?
            """,
            (row["matched_medicine_id"],),
        ).fetchone()
        if m_row is not None:
            med_info = {
                "id": m_row["id"],
                "name": m_row["name"],
                "generic_name": m_row["generic_name"],
                "category": m_row["category"],
                "used_for": m_row["common_uses"] or m_row["general_purpose"],
                "how_it_works": m_row["mechanism_of_action"],
                "side_effects": m_row["side_effects"],
                "precautions": m_row["precautions"],
                "contraindications": m_row["contraindications"],
                "drug_interactions": m_row["drug_interactions"],
            }

    return {
        "id": row["id"],
        "prescription_id": row["prescription_id"],
        "medicine_name": row["medicine_name"],
        "raw_text": row["raw_text"] or "",
        "strength": row["strength"] or "",
        "dosage": row["dosage"] or "",
        "frequency": row["frequency"] or "",
        "duration": row["duration"] or "",
        "instructions": row["instructions"] or "",
        "matched_medicine_id": row["matched_medicine_id"],
        "matched_medicine_name": row["matched_medicine_name"],
        "suggestions": [] if norm_label == "low" and not bool(row["verified"]) else suggestions,
        "confidence_score": row["confidence_score"],
        "confidence_label": norm_label,
        "verified": bool(row["verified"]),
        "medicine_info": med_info,
    }


def _serialize_prescription(row, medicines: list[dict] | None = None) -> dict:
    has_pre = bool(row["preprocessed_filename"])
    data = {
        "id": row["id"],
        "original_filename": row["original_filename"],
        "mime_type": row["mime_type"],
        "file_size_bytes": row["file_size_bytes"],
        "image_width": row["image_width"],
        "image_height": row["image_height"],
        "status": row["status"],
        "prescription_type": row["prescription_type"] or "digital",
        "prescription_date": row["prescription_date"],
        "doctor_name": row["doctor_name"],
        "patient_name": row["patient_name"],
        "extraction_method": row["extraction_method"],
        "detected_type": row["detected_type"],
        "detected_type_reason": row["detected_type_reason"],
        "avg_confidence": row["avg_confidence"],
        "ocr_status": row["ocr_status"],
        "ocr_text": row["ocr_text"],
        "notes": row["notes"],
        "uploaded_at": row["uploaded_at"],
        "image_url": f"/api/prescriptions/{row['id']}/image",
        "preprocessed_url": f"/api/prescriptions/{row['id']}/preprocessed" if has_pre else None,
    }
    if medicines is not None:
        data["medicines"] = medicines
    return data


def _load_full_prescription(db, prescription_id: int, user_id: int) -> dict | None:
    row = db.execute(
        "SELECT * FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, user_id),
    ).fetchone()
    if row is None:
        return None
    med_rows = db.execute(
        "SELECT * FROM prescription_medicines WHERE prescription_id = ? ORDER BY id ASC",
        (prescription_id,),
    ).fetchall()
    meds = [_serialize_medicine_row(m, db=db) for m in med_rows]
    data = _serialize_prescription(row, meds)
    data["ocr_text"] = fix_mojibake(row["ocr_text"] or "") or None
    parsed = parse_structured_prescription(row["ocr_text"] or "", db=db)
    # Enrich each card with extraction evidence (matching_method + route) without inventing data
    by_raw = {pm["raw_text"]: pm for pm in parsed["medicines"]}
    for m in meds:
        pm = by_raw.get(m["raw_text"])
        if pm:
            m["matching_method"] = pm.get("matching_method", "fuzzy_match" if m["suggestions"] else "unmatched")
            m["route"] = pm.get("route", "")
        else:
            top_score = m["suggestions"][0]["score"] if m["suggestions"] else 0
            m["matching_method"] = (
                "exact_generic" if top_score >= 99 else
                "exact_brand" if top_score >= 97 else
                "fuzzy_match" if m["suggestions"] else "unmatched"
            )
            m["route"] = ""
    data["sections"] = {
        "doctor": parsed["doctor"],
        "hospital": parsed["hospital"],
        "patient": parsed["patient"],
        "other_info": parsed["other_info"],
        "unrecognized_lines": parsed["unrecognized_lines"],
    }
    reliable_ids = [
        m["matched_medicine_id"]
        for m in meds
        if m["matched_medicine_id"] and (m["verified"] or m["confidence_label"] == "high")
    ]
    data["interaction_check"] = check_verified_interactions(db, reliable_ids)
    data["interaction_check"]["basis"] = "ai_recognized_and_confirmed"
    return data


def _insert_medicines(db, rx_id: int, meds: list[dict]) -> None:
    for med in meds:
        db.execute(
            """
            INSERT INTO prescription_medicines (
                prescription_id, medicine_name, raw_text, strength, dosage,
                frequency, duration, instructions, matched_medicine_id,
                matched_medicine_name, suggestions_json, confidence_score,
                confidence_label, verified
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rx_id,
                med["medicine_name"],
                med["raw_text"],
                med["strength"],
                med["dosage"],
                med["frequency"],
                med["duration"],
                med["instructions"],
                med["matched_medicine_id"],
                med["matched_medicine_name"],
                json.dumps(med["suggestions"]),
                med["confidence_score"],
                med["confidence_label"],
                0,
            ),
        )


@prescriptions_bp.route("/capabilities", methods=["GET"])
@login_required
def capabilities():
    return jsonify(
        {
            "digital_ocr": get_ocr_capabilities(),
            "handwriting_htr": get_htr_capabilities(),
        }
    )


@prescriptions_bp.route("", methods=["GET"])
@login_required
def list_prescriptions():
    rx_type = (request.args.get("type") or "").strip().lower()
    db = get_db()
    if rx_type in ("digital", "handwritten"):
        rows = db.execute(
            "SELECT * FROM uploaded_prescriptions WHERE user_id = ? AND prescription_type = ? ORDER BY uploaded_at DESC, id DESC",
            (session["user_id"], rx_type),
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT * FROM uploaded_prescriptions WHERE user_id = ? ORDER BY uploaded_at DESC, id DESC",
            (session["user_id"],),
        ).fetchall()

    items = []
    for r in rows:
        cnt = db.execute("SELECT COUNT(*) AS cnt FROM prescription_medicines WHERE prescription_id = ?", (r["id"],)).fetchone()["cnt"]
        vcnt = db.execute("SELECT COUNT(*) AS cnt FROM prescription_medicines WHERE prescription_id = ? AND verified = 1", (r["id"],)).fetchone()["cnt"]
        d = _serialize_prescription(r)
        d["medicine_count"] = cnt
        d["verified_count"] = vcnt
        items.append(d)

    return jsonify(
        {
            "prescriptions": items,
            "total": len(items),
            "ocr": get_ocr_capabilities(),
            "htr": get_htr_capabilities(),
        }
    )


@prescriptions_bp.route("/verified-medicines", methods=["GET"])
@login_required
def list_verified_medicines():
    db = get_db()
    rows = db.execute(
        """
        SELECT pm.*, up.original_filename, up.prescription_type, up.prescription_date
        FROM prescription_medicines pm
        JOIN uploaded_prescriptions up ON up.id = pm.prescription_id
        WHERE up.user_id = ? AND pm.verified = 1
        ORDER BY pm.id DESC
        """,
        (session["user_id"],),
    ).fetchall()
    return jsonify(
        {
            "medicines": [
                {
                    **_serialize_medicine_row(r),
                    "source_file": r["original_filename"],
                    "prescription_type": r["prescription_type"],
                    "prescription_date": r["prescription_date"],
                }
                for r in rows
            ],
            "total": len(rows),
        }
    )


@prescriptions_bp.route("/digital/upload", methods=["POST"])
@login_required
def upload_digital_prescription():
    if "file" not in request.files:
        return jsonify({"error": "No file part found in the upload request."}), 400
    try:
        meta = validate_and_save_prescription_doc(request.files["file"], current_app.config["UPLOAD_FOLDER"])
    except PrescriptionFileError as exc:
        return jsonify({"error": str(exc)}), 400

    classification = classify_prescription_document(meta["file_path"], meta["mime_type"])
    extraction = extract_document_text(meta["file_path"], meta["mime_type"])
    raw_text = extraction["raw_text"]

    db = get_db()
    parsed = parse_structured_prescription(raw_text, db=db)
    rx_meta = {
        "prescription_date": parsed["patient"]["prescription_date"],
        "doctor_name": parsed["doctor"]["name"],
        "patient_name": parsed["patient"]["name"],
    }
    extracted_meds = parsed["medicines"]

    cursor = db.execute(
        """
        INSERT INTO uploaded_prescriptions (
            user_id, original_filename, stored_filename, file_path, mime_type,
            file_size_bytes, image_width, image_height, status, prescription_type,
            prescription_date, doctor_name, patient_name, extraction_method,
            detected_type, detected_type_reason, ocr_status, ocr_text, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["user_id"],
            meta["original_filename"],
            meta["stored_filename"],
            meta["file_path"],
            meta["mime_type"],
            meta["file_size_bytes"],
            meta["image_width"],
            meta["image_height"],
            "processed" if extracted_meds else "uploaded",
            "digital",
            rx_meta["prescription_date"],
            rx_meta["doctor_name"],
            rx_meta["patient_name"],
            extraction["extraction_method"],
            classification["detected_type"],
            classification["reason"],
            extraction["extraction_status"],
            raw_text or None,
            (request.form.get("notes") or "").strip()[:500] or None,
        ),
    )
    rx_id = cursor.lastrowid
    _insert_medicines(db, rx_id, extracted_meds)
    db.commit()

    log_activity(
        session["user_id"],
        "prescription_uploaded",
        f"Analyzed digital prescription '{meta['original_filename']}' ({len(extracted_meds)} medicine(s)).",
        "prescription",
        rx_id,
    )

    return jsonify(
        {
            "message": "Digital prescription analyzed. Please verify all details.",
            "ocr_message": extraction["message"],
            "classification": classification,
            "prescription": _load_full_prescription(db, rx_id, session["user_id"]),
        }
    ), 201


@prescriptions_bp.route("/handwritten/upload", methods=["POST"])
@login_required
def upload_handwritten_prescription():
    if "file" not in request.files:
        return jsonify({"error": "No file part found in the upload request."}), 400
    try:
        meta = validate_and_save_prescription_doc(request.files["file"], current_app.config["UPLOAD_FOLDER"])
    except PrescriptionFileError as exc:
        return jsonify({"error": str(exc)}), 400

    if meta["mime_type"] == "application/pdf":
        remove_stored_file(meta["file_path"], current_app.config["UPLOAD_FOLDER"])
        return jsonify(
            {
                "error": (
                    "Please upload handwritten prescriptions as JPG, JPEG, or PNG images. "
                    "(For text-based digital PDFs, use the Digital Prescription tab.)"
                )
            }
        ), 400

    classification = classify_prescription_document(meta["file_path"], meta["mime_type"])
    try:
        htr = recognize_handwritten_prescription(meta["file_path"], current_app.config["UPLOAD_FOLDER"])
    except Exception as exc:
        remove_stored_file(meta["file_path"], current_app.config["UPLOAD_FOLDER"])
        return jsonify({"error": f"Handwriting recognition failed: {exc}"}), 500

    raw_text = htr["raw_text"]
    db = get_db()
    rx_meta = extract_prescription_metadata(raw_text)
    extracted_meds = extract_medicines_from_text(
        raw_text, db=db, line_confidences=htr["line_confidences"], allow_unmatched_lines=True
    )

    cursor = db.execute(
        """
        INSERT INTO uploaded_prescriptions (
            user_id, original_filename, stored_filename, file_path, mime_type,
            file_size_bytes, image_width, image_height, status, prescription_type,
            prescription_date, doctor_name, patient_name, extraction_method,
            detected_type, detected_type_reason, preprocessed_filename,
            preprocessed_path, avg_confidence, ocr_status, ocr_text, notes
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["user_id"],
            meta["original_filename"],
            meta["stored_filename"],
            meta["file_path"],
            meta["mime_type"],
            meta["file_size_bytes"],
            meta["image_width"],
            meta["image_height"],
            "needs_verification",
            "handwritten",
            rx_meta["prescription_date"],
            rx_meta["doctor_name"],
            rx_meta["patient_name"],
            htr["extraction_method"],
            classification["detected_type"],
            classification["reason"],
            htr["preprocessed_filename"],
            htr["preprocessed_path"],
            htr["avg_confidence"],
            "extracted" if extracted_meds else "no_text_found",
            raw_text or None,
            (request.form.get("notes") or "").strip()[:500] or None,
        ),
    )
    rx_id = cursor.lastrowid
    _insert_medicines(db, rx_id, extracted_meds)
    db.commit()

    log_activity(
        session["user_id"],
        "prescription_uploaded",
        f"Recognized handwritten prescription '{meta['original_filename']}' ({htr['line_count']} line(s)).",
        "prescription",
        rx_id,
    )

    return jsonify(
        {
            "message": htr["message"],
            "model_name": htr["model_name"],
            "preprocessing_steps": htr["preprocessing_steps"],
            "classification": classification,
            "prescription": _load_full_prescription(db, rx_id, session["user_id"]),
        }
    ), 201


@prescriptions_bp.route("/<int:prescription_id>/reparse", methods=["POST"])
@login_required
def reparse_corrected_text(prescription_id: int):
    """Re-parse user-corrected raw OCR text into fresh structured medicine rows."""
    db = get_db()
    row = db.execute(
        "SELECT * FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Prescription record not found."}), 404

    data = request.get_json(silent=True) or {}
    corrected_text = (data.get("ocr_text") or "").strip()
    if not corrected_text:
        return jsonify({"error": "Corrected text cannot be empty."}), 400

    if row["prescription_type"] == "handwritten":
        rx_meta = extract_prescription_metadata(corrected_text)
        meds = extract_medicines_from_text(
            corrected_text,
            db=db,
            allow_unmatched_lines=True,
        )
    else:
        parsed = parse_structured_prescription(corrected_text, db=db)
        rx_meta = {
            "prescription_date": parsed["patient"]["prescription_date"],
            "doctor_name": parsed["doctor"]["name"],
            "patient_name": parsed["patient"]["name"],
        }
        meds = parsed["medicines"]

    db.execute(
        """
        UPDATE uploaded_prescriptions
        SET ocr_text = ?, prescription_date = COALESCE(?, prescription_date),
            doctor_name = COALESCE(?, doctor_name), patient_name = COALESCE(?, patient_name)
        WHERE id = ?
        """,
        (corrected_text, rx_meta["prescription_date"], rx_meta["doctor_name"], rx_meta["patient_name"], prescription_id),
    )
    db.execute("DELETE FROM prescription_medicines WHERE prescription_id = ?", (prescription_id,))
    _insert_medicines(db, prescription_id, meds)
    db.commit()

    return jsonify(
        {
            "message": f"Re-parsed corrected text into {len(meds)} medicine item(s).",
            "prescription": _load_full_prescription(db, prescription_id, session["user_id"]),
        }
    )


@prescriptions_bp.route("/upload", methods=["POST"])
@login_required
def upload_prescription():
    """Legacy image upload endpoint kept intact for backwards compatibility."""
    if "file" not in request.files:
        return jsonify({"error": "No file part found in the upload request."}), 400
    try:
        meta = validate_and_save_image(
            request.files["file"],
            current_app.config["UPLOAD_FOLDER"],
            current_app.config["ALLOWED_EXTENSIONS"],
        )
    except FileValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    ocr_result = extract_text_local(meta["file_path"])
    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO uploaded_prescriptions
            (user_id, original_filename, stored_filename, file_path, mime_type,
             file_size_bytes, image_width, image_height, status, prescription_type,
             ocr_status, ocr_text, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            session["user_id"], meta["original_filename"], meta["stored_filename"],
            meta["file_path"], meta["mime_type"], meta["file_size_bytes"],
            meta["image_width"], meta["image_height"], "uploaded", "digital",
            ocr_result["ocr_status"], ocr_result["ocr_text"],
            (request.form.get("notes") or "").strip()[:500] or None,
        ),
    )
    db.commit()
    return jsonify(
        {
            "message": "Prescription image uploaded safely.",
            "ocr_message": ocr_result["message"],
            "prescription": _load_full_prescription(db, cursor.lastrowid, session["user_id"]),
        }
    ), 201


@prescriptions_bp.route("/<int:prescription_id>", methods=["GET"])
@login_required
def get_prescription(prescription_id: int):
    payload = _load_full_prescription(get_db(), prescription_id, session["user_id"])
    if payload is None:
        return jsonify({"error": "Prescription record not found."}), 404
    return jsonify({"prescription": payload})


@prescriptions_bp.route("/<int:prescription_id>/medicines/<int:med_id>", methods=["PATCH"])
@login_required
def update_extracted_medicine(prescription_id: int, med_id: int):
    db = get_db()
    if not db.execute("SELECT id FROM uploaded_prescriptions WHERE id = ? AND user_id = ?", (prescription_id, session["user_id"])).fetchone():
        return jsonify({"error": "Prescription record not found."}), 404
    existing = db.execute("SELECT * FROM prescription_medicines WHERE id = ? AND prescription_id = ?", (med_id, prescription_id)).fetchone()
    if existing is None:
        return jsonify({"error": "Extracted medicine row not found."}), 404

    data = request.get_json(silent=True) or {}
    medicine_name = (data.get("medicine_name") if data.get("medicine_name") is not None else existing["medicine_name"]).strip()
    if not medicine_name:
        return jsonify({"error": "Medicine name cannot be empty."}), 400

    strength = (data.get("strength") if data.get("strength") is not None else existing["strength"]).strip()
    dosage = (data.get("dosage") if data.get("dosage") is not None else existing["dosage"]).strip()
    frequency = (data.get("frequency") if data.get("frequency") is not None else existing["frequency"]).strip()
    duration = (data.get("duration") if data.get("duration") is not None else existing["duration"]).strip()
    instructions = (data.get("instructions") if data.get("instructions") is not None else existing["instructions"]).strip()
    verified = 1 if data.get("verified", existing["verified"]) else 0

    suggestions = fuzzy_match_medicines(db, medicine_name, limit=3)
    top = suggestions[0] if suggestions else None
    matched_id = top["id"] if (top and top["score"] >= 85.0) else None
    matched_name = top["name"] if (top and top["score"] >= 85.0) else None

    if data.get("matched_medicine_id") is not None:
        explicit = db.execute("SELECT id, name FROM medicines WHERE id = ?", (data["matched_medicine_id"],)).fetchone()
        if explicit:
            matched_id, matched_name = explicit["id"], explicit["name"]

    db.execute(
        """
        UPDATE prescription_medicines
        SET medicine_name = ?, strength = ?, dosage = ?, frequency = ?,
            duration = ?, instructions = ?, matched_medicine_id = ?,
            matched_medicine_name = ?, suggestions_json = ?,
            confidence_label = ?, verified = ?
        WHERE id = ? AND prescription_id = ?
        """,
        (
            medicine_name, strength, dosage, frequency, duration, instructions,
            matched_id, matched_name, json.dumps(suggestions),
            "high" if verified else existing["confidence_label"], verified,
            med_id, prescription_id,
        ),
    )
    db.commit()
    return jsonify(
        {
            "message": "Medicine details updated.",
            "prescription": _load_full_prescription(db, prescription_id, session["user_id"]),
        }
    )


@prescriptions_bp.route("/<int:prescription_id>/medicines", methods=["POST"])
@login_required
def add_prescription_medicine(prescription_id: int):
    """Allow users to manually add a medicine entry to a saved prescription."""
    db = get_db()
    if not db.execute(
        "SELECT id FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone():
        return jsonify({"error": "Prescription record not found."}), 404

    data = request.get_json(silent=True) or {}
    medicine_name = (data.get("medicine_name") or "").strip()
    if not medicine_name:
        return jsonify({"error": "Medicine name is required."}), 400

    suggestions = fuzzy_match_medicines(db, medicine_name, limit=3)
    top = suggestions[0] if suggestions else None
    matched_id = top["id"] if (top and top["score"] >= 85.0) else None
    matched_name = top["name"] if (top and top["score"] >= 85.0) else None
    verified = 1 if data.get("verified", True) else 0

    db.execute(
        """
        INSERT INTO prescription_medicines (
            prescription_id, medicine_name, raw_text, strength, dosage,
            frequency, duration, instructions, matched_medicine_id,
            matched_medicine_name, suggestions_json, confidence_score,
            confidence_label, verified
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            prescription_id,
            medicine_name,
            f"Manually added: {medicine_name}",
            (data.get("strength") or "").strip(),
            (data.get("dosage") or "").strip(),
            (data.get("frequency") or "").strip(),
            (data.get("duration") or "").strip(),
            (data.get("instructions") or "").strip(),
            matched_id,
            matched_name,
            json.dumps(suggestions),
            None,
            "high" if verified else "medium",
            verified,
        ),
    )
    db.commit()
    return jsonify(
        {
            "message": "Medicine added to prescription.",
            "prescription": _load_full_prescription(db, prescription_id, session["user_id"]),
        }
    ), 201


@prescriptions_bp.route("/<int:prescription_id>/medicines/<int:med_id>", methods=["DELETE"])
@login_required
def delete_prescription_medicine(prescription_id: int, med_id: int):
    db = get_db()
    if not db.execute(
        "SELECT id FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone():
        return jsonify({"error": "Prescription record not found."}), 404
    cur = db.execute(
        "DELETE FROM prescription_medicines WHERE id = ? AND prescription_id = ?",
        (med_id, prescription_id),
    )
    if cur.rowcount == 0:
        return jsonify({"error": "Medicine entry not found."}), 404
    db.commit()
    return jsonify(
        {
            "message": "Medicine entry removed.",
            "prescription": _load_full_prescription(db, prescription_id, session["user_id"]),
        }
    )


@prescriptions_bp.route("/<int:prescription_id>/image", methods=["GET"])
@login_required
def get_prescription_image(prescription_id: int):
    row = get_db().execute(
        "SELECT file_path, mime_type, original_filename FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Prescription file not found."}), 404
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    file_path = Path(row["file_path"]).resolve()
    if upload_dir not in file_path.parents or not file_path.is_file():
        return jsonify({"error": "Stored file is missing on the server."}), 404
    return send_file(BytesIO(file_path.read_bytes()), mimetype=row["mime_type"], download_name=row["original_filename"])


@prescriptions_bp.route("/<int:prescription_id>/preprocessed", methods=["GET"])
@login_required
def get_preprocessed_image(prescription_id: int):
    row = get_db().execute(
        "SELECT preprocessed_path FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone()
    if row is None or not row["preprocessed_path"]:
        return jsonify({"error": "Preprocessed preview not available."}), 404
    pre_dir = (Path(current_app.config["UPLOAD_FOLDER"]) / "preprocessed").resolve()
    file_path = Path(row["preprocessed_path"]).resolve()
    if pre_dir not in file_path.parents or not file_path.is_file():
        return jsonify({"error": "Preprocessed image is missing."}), 404
    return send_file(BytesIO(file_path.read_bytes()), mimetype="image/png")


@prescriptions_bp.route("/<int:prescription_id>", methods=["DELETE"])
@login_required
def delete_prescription(prescription_id: int):
    db = get_db()
    row = db.execute(
        "SELECT id, original_filename, file_path, preprocessed_path FROM uploaded_prescriptions WHERE id = ? AND user_id = ?",
        (prescription_id, session["user_id"]),
    ).fetchone()
    if row is None:
        return jsonify({"error": "Prescription record not found."}), 404
    remove_stored_file(row["file_path"], current_app.config["UPLOAD_FOLDER"])
    if row["preprocessed_path"]:
        pre_dir = (Path(current_app.config["UPLOAD_FOLDER"]) / "preprocessed").resolve()
        target = Path(row["preprocessed_path"]).resolve()
        if pre_dir in target.parents and target.exists():
            target.unlink(missing_ok=True)
    db.execute("DELETE FROM uploaded_prescriptions WHERE id = ?", (prescription_id,))
    db.commit()
    log_activity(session["user_id"], "prescription_deleted", f"Deleted prescription '{row['original_filename']}'.", "prescription", prescription_id)
    return jsonify({"message": "Prescription deleted successfully."})
