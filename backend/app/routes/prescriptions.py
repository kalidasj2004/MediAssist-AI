"""Prescription image upload, listing, preview serving, and deletion endpoints."""

from io import BytesIO
from pathlib import Path
from flask import Blueprint, current_app, jsonify, request, send_file, session

from app.database import get_db, log_activity
from app.services.file_service import (
    FileValidationError,
    remove_stored_file,
    validate_and_save_image,
)
from app.services.ocr_service import extract_text_local, get_ocr_capabilities
from app.utils.auth_decorators import login_required

prescriptions_bp = Blueprint("prescriptions", __name__, url_prefix="/api/prescriptions")


def _serialize_prescription(row) -> dict:
    return {
        "id": row["id"],
        "original_filename": row["original_filename"],
        "mime_type": row["mime_type"],
        "file_size_bytes": row["file_size_bytes"],
        "image_width": row["image_width"],
        "image_height": row["image_height"],
        "status": row["status"],
        "ocr_status": row["ocr_status"],
        "ocr_text": row["ocr_text"],
        "notes": row["notes"],
        "uploaded_at": row["uploaded_at"],
        "image_url": f"/api/prescriptions/{row['id']}/image",
    }


@prescriptions_bp.route("", methods=["GET"])
@login_required
def list_prescriptions():
    """List prescription images uploaded by the currently logged-in user."""
    db = get_db()
    rows = db.execute(
        """
        SELECT * FROM uploaded_prescriptions
        WHERE user_id = ?
        ORDER BY uploaded_at DESC, id DESC
        """,
        (session["user_id"],),
    ).fetchall()

    return jsonify(
        {
            "prescriptions": [_serialize_prescription(r) for r in rows],
            "total": len(rows),
            "ocr": get_ocr_capabilities(),
        }
    )


@prescriptions_bp.route("/upload", methods=["POST"])
@login_required
def upload_prescription():
    """Validate and safely store a prescription image; run optional local OCR."""
    if "file" not in request.files:
        return jsonify({"error": "No file part found in the upload request."}), 400

    file_storage = request.files["file"]
    notes = (request.form.get("notes") or "").strip()[:500]
    run_ocr = (request.form.get("run_ocr") or "true").lower() == "true"

    try:
        meta = validate_and_save_image(
            file_storage=file_storage,
            upload_folder=current_app.config["UPLOAD_FOLDER"],
            allowed_extensions=current_app.config["ALLOWED_EXTENSIONS"],
        )
    except FileValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    ocr_status = "not_run"
    ocr_text = None
    ocr_message = "Image saved without running OCR."

    if run_ocr:
        ocr_result = extract_text_local(meta["file_path"])
        ocr_status = ocr_result["ocr_status"]
        ocr_text = ocr_result["ocr_text"]
        ocr_message = ocr_result["message"]

    db = get_db()
    cursor = db.execute(
        """
        INSERT INTO uploaded_prescriptions
            (user_id, original_filename, stored_filename, file_path, mime_type,
             file_size_bytes, image_width, image_height, status, ocr_status, ocr_text, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            "uploaded",
            ocr_status,
            ocr_text,
            notes or None,
        ),
    )
    db.commit()
    prescription_id = cursor.lastrowid

    log_activity(
        user_id=session["user_id"],
        action_type="prescription_uploaded",
        description=f"Uploaded prescription image '{meta['original_filename']}'.",
        entity_type="prescription",
        entity_id=prescription_id,
    )

    row = db.execute(
        "SELECT * FROM uploaded_prescriptions WHERE id = ?",
        (prescription_id,),
    ).fetchone()

    return jsonify(
        {
            "message": "Prescription image uploaded and stored safely.",
            "ocr_message": ocr_message,
            "prescription": _serialize_prescription(row),
        }
    ), 201


@prescriptions_bp.route("/<int:prescription_id>/image", methods=["GET"])
@login_required
def get_prescription_image(prescription_id: int):
    """Serve an uploaded prescription image only to its owning user."""
    db = get_db()
    row = db.execute(
        """
        SELECT file_path, mime_type, original_filename
        FROM uploaded_prescriptions
        WHERE id = ? AND user_id = ?
        """,
        (prescription_id, session["user_id"]),
    ).fetchone()

    if row is None:
        return jsonify({"error": "Prescription image not found."}), 404

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    file_path = Path(row["file_path"]).resolve()

    if upload_dir not in file_path.parents or not file_path.is_file():
        return jsonify({"error": "Stored image file is missing on the server."}), 404

    # Read into memory and close the file handle immediately so Windows allows deleting later
    image_bytes = file_path.read_bytes()
    return send_file(BytesIO(image_bytes), mimetype=row["mime_type"])


@prescriptions_bp.route("/<int:prescription_id>", methods=["DELETE"])
@login_required
def delete_prescription(prescription_id: int):
    """Delete a prescription record and its stored image file."""
    db = get_db()
    row = db.execute(
        """
        SELECT id, original_filename, file_path
        FROM uploaded_prescriptions
        WHERE id = ? AND user_id = ?
        """,
        (prescription_id, session["user_id"]),
    ).fetchone()

    if row is None:
        return jsonify({"error": "Prescription record not found."}), 404

    remove_stored_file(row["file_path"], current_app.config["UPLOAD_FOLDER"])
    db.execute("DELETE FROM uploaded_prescriptions WHERE id = ?", (prescription_id,))
    db.commit()

    log_activity(
        user_id=session["user_id"],
        action_type="prescription_deleted",
        description=f"Deleted prescription image '{row['original_filename']}'.",
        entity_type="prescription",
        entity_id=prescription_id,
    )

    return jsonify({"message": "Prescription deleted successfully."})
