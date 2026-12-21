"""Medicine information lookup, filtering, suggestions, and detail endpoints."""

from flask import Blueprint, jsonify, request, session
from app.database import get_db, log_activity
from app.utils.auth_decorators import login_required

medicines_bp = Blueprint("medicines", __name__, url_prefix="/api/medicines")


def _serialize_medicine(row, include_full: bool = True) -> dict:
    base = {
        "id": row["id"],
        "name": row["name"],
        "generic_name": row["generic_name"],
        "brand_names": row["brand_names"] or "",
        "category": row["category"],
        "dosage_forms": row["dosage_forms"] or "",
        "general_purpose": row["general_purpose"],
    }
    if not include_full:
        return base

    base.update(
        {
            "common_uses": row["common_uses"],
            "mechanism_of_action": row["mechanism_of_action"] or "",
            "side_effects": row["side_effects"],
            "precautions": row["precautions"],
            "contraindications": row["contraindications"] or "",
            "drug_interactions": row["drug_interactions"] or "",
            "storage_info": row["storage_info"] or "",
            "disclaimer": row["disclaimer"],
            "source_note": row["source_note"],
            "created_at": row["created_at"],
        }
    )
    return base


@medicines_bp.route("", methods=["GET"])
@login_required
def list_medicines():
    """Case-insensitive partial search across name, generic, brands, category & uses."""
    query = (request.args.get("q") or "").strip()
    category = (request.args.get("category") or "").strip()
    limit = request.args.get("limit", type=int)

    sql = "SELECT * FROM medicines WHERE 1=1"
    params = []

    if query:
        like_term = f"%{query}%"
        sql += (
            " AND (name LIKE ? COLLATE NOCASE"
            " OR generic_name LIKE ? COLLATE NOCASE"
            " OR brand_names LIKE ? COLLATE NOCASE"
            " OR category LIKE ? COLLATE NOCASE"
            " OR general_purpose LIKE ? COLLATE NOCASE"
            " OR common_uses LIKE ? COLLATE NOCASE)"
        )
        params.extend([like_term] * 6)

    if category and category.lower() != "all":
        sql += " AND category = ?"
        params.append(category)

    # Prioritize exact/prefix matches on name when searching
    if query:
        prefix = f"{query}%"
        sql += (
            " ORDER BY CASE"
            " WHEN name LIKE ? COLLATE NOCASE THEN 0"
            " WHEN brand_names LIKE ? COLLATE NOCASE THEN 1"
            " WHEN generic_name LIKE ? COLLATE NOCASE THEN 2"
            " ELSE 3 END, name ASC"
        )
        params.extend([prefix, prefix, prefix])
    else:
        sql += " ORDER BY name ASC"

    if limit and limit > 0:
        sql += " LIMIT ?"
        params.append(min(limit, 500))

    db = get_db()
    rows = db.execute(sql, params).fetchall()

    category_rows = db.execute(
        """
        SELECT category, COUNT(*) AS count
        FROM medicines
        GROUP BY category
        ORDER BY category ASC
        """
    ).fetchall()
    categories = [r["category"] for r in category_rows]
    category_counts = [{"name": r["category"], "count": r["count"]} for r in category_rows]

    if query:
        log_activity(
            user_id=session["user_id"],
            action_type="medicine_search",
            description=f"Searched medicines for '{query[:40]}'.",
            entity_type="medicine",
        )

    return jsonify(
        {
            "medicines": [_serialize_medicine(r) for r in rows],
            "total": len(rows),
            "categories": categories,
            "category_counts": category_counts,
            "notice": (
                "Educational medical information only. Always consult a qualified "
                "doctor or licensed pharmacist before making medication decisions."
            ),
        }
    )


@medicines_bp.route("/suggestions", methods=["GET"])
@login_required
def medicine_suggestions():
    """Return fast autocomplete suggestions matching name, generic, or brand names."""
    query = (request.args.get("q") or "").strip()
    if len(query) < 2:
        return jsonify({"suggestions": []})

    like_term = f"%{query}%"
    prefix = f"{query}%"
    db = get_db()
    rows = db.execute(
        """
        SELECT id, name, generic_name, brand_names, category, dosage_forms, general_purpose
        FROM medicines
        WHERE name LIKE ? COLLATE NOCASE
           OR generic_name LIKE ? COLLATE NOCASE
           OR brand_names LIKE ? COLLATE NOCASE
           OR category LIKE ? COLLATE NOCASE
        ORDER BY CASE
            WHEN name LIKE ? COLLATE NOCASE THEN 0
            WHEN brand_names LIKE ? COLLATE NOCASE THEN 1
            WHEN generic_name LIKE ? COLLATE NOCASE THEN 2
            ELSE 3 END, name ASC
        LIMIT 8
        """,
        (like_term, like_term, like_term, like_term, prefix, prefix, prefix),
    ).fetchall()

    return jsonify({"suggestions": [_serialize_medicine(r, include_full=False) for r in rows]})


@medicines_bp.route("/<int:medicine_id>", methods=["GET"])
@login_required
def get_medicine(medicine_id: int):
    """Return full clinical details for a single medicine record."""
    db = get_db()
    row = db.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
    if row is None:
        return jsonify({"error": "Medicine record not found."}), 404

    return jsonify({"medicine": _serialize_medicine(row)})
