"""Dashboard summary endpoint providing live metrics, modules, and user activity."""

from flask import Blueprint, jsonify, session
from app.database import get_db
from app.services.ocr_service import get_ocr_capabilities
from app.utils.auth_decorators import login_required

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")


@dashboard_bp.route("/summary", methods=["GET"])
@login_required
def summary():
    """Return dashboard counts and recent activity for the logged-in user."""
    user_id = session["user_id"]
    db = get_db()

    med_count = db.execute("SELECT COUNT(*) AS count FROM medicines").fetchone()["count"]
    rx_count = db.execute(
        "SELECT COUNT(*) AS count FROM uploaded_prescriptions WHERE user_id = ?",
        (user_id,),
    ).fetchone()["count"]
    report_count = db.execute(
        "SELECT COUNT(*) AS count FROM medical_reports WHERE user_id = ?",
        (user_id,),
    ).fetchone()["count"]
    activity_count = db.execute(
        "SELECT COUNT(*) AS count FROM user_activity WHERE user_id = ?",
        (user_id,),
    ).fetchone()["count"]

    recent_activity = [
        {
            "id": row["id"],
            "action_type": row["action_type"],
            "description": row["description"],
            "entity_type": row["entity_type"],
            "entity_id": row["entity_id"],
            "created_at": row["created_at"],
        }
        for row in db.execute(
            """
            SELECT id, action_type, description, entity_type, entity_id, created_at
            FROM user_activity
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 8
            """,
            (user_id,),
        ).fetchall()
    ]

    return jsonify(
        {
            "stats": {
                "medicines_indexed": med_count,
                "prescriptions_uploaded": rx_count,
                "reports_analyzed": report_count,
                "saved_records": rx_count + report_count,
                "activities_recorded": activity_count,
            },
            "ocr": get_ocr_capabilities(),
            "recent_activity": recent_activity,
        }
    )
