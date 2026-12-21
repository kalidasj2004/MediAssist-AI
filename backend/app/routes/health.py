"""Health check endpoint for verifying frontend-backend communication."""

from flask import Blueprint, jsonify
from app.database import get_db
from app.services.ocr_service import get_ocr_capabilities

health_bp = Blueprint("health", __name__, url_prefix="/api")


@health_bp.route("/health", methods=["GET"])
def health_check():
    """Return backend status, database connectivity, and OCR availability."""
    db = get_db()
    med_count = db.execute("SELECT COUNT(*) AS count FROM medicines").fetchone()["count"]
    return jsonify(
        {
            "status": "ok",
            "service": "MediAssist AI",
            "database": "connected",
            "medicine_records": med_count,
            "ocr": get_ocr_capabilities(),
        }
    )
