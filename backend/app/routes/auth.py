"""User authentication endpoints: register, login, logout, and current session."""

import sqlite3
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from app.database import get_db, log_activity
from app.utils.auth_decorators import login_required
from app.utils.validators import validate_login, validate_registration

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _serialize_user(row) -> dict:
    """Return public user profile fields (never expose password_hash)."""
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


@auth_bp.route("/register", methods=["POST"])
def register():
    """Create a new user account with a securely hashed password."""
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    error = validate_registration(full_name, email, password)
    if error:
        return jsonify({"error": error}), 400

    password_hash = generate_password_hash(password)
    db = get_db()

    try:
        cursor = db.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (?, ?, ?)
            """,
            (full_name, email, password_hash),
        )
        db.commit()
        user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email already exists."}), 409

    user_row = db.execute(
        "SELECT id, full_name, email, role, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()

    session.clear()
    session.permanent = True
    session["user_id"] = user_id

    log_activity(
        user_id=user_id,
        action_type="account_created",
        description="Created MediAssist AI account.",
        entity_type="user",
        entity_id=user_id,
    )

    return jsonify(
        {
            "message": "Account registered successfully.",
            "user": _serialize_user(user_row),
        }
    ), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate an existing user and start a server-side session."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    error = validate_login(email, password)
    if error:
        return jsonify({"error": error}), 400

    db = get_db()
    user_row = db.execute(
        "SELECT id, full_name, email, password_hash, role, created_at FROM users WHERE email = ?",
        (email,),
    ).fetchone()

    if user_row is None or not check_password_hash(user_row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session.clear()
    session.permanent = True
    session["user_id"] = user_row["id"]

    log_activity(
        user_id=user_row["id"],
        action_type="login",
        description="Signed in to MediAssist AI.",
        entity_type="user",
        entity_id=user_row["id"],
    )

    return jsonify(
        {
            "message": "Login successful.",
            "user": _serialize_user(user_row),
        }
    )


@auth_bp.route("/logout", methods=["POST"])
def logout():
    """Log out the current user and clear their session cookie."""
    user_id = session.get("user_id")
    if user_id:
        log_activity(
            user_id=user_id,
            action_type="logout",
            description="Signed out of MediAssist AI.",
            entity_type="user",
            entity_id=user_id,
        )
    session.clear()
    return jsonify({"message": "Logged out successfully."})


@auth_bp.route("/me", methods=["GET"])
@login_required
def current_user():
    """Return profile information for the currently authenticated user."""
    db = get_db()
    user_row = db.execute(
        "SELECT id, full_name, email, role, created_at FROM users WHERE id = ?",
        (session["user_id"],),
    ).fetchone()

    if user_row is None:
        session.clear()
        return jsonify({"error": "User session is no longer valid."}), 401

    return jsonify({"user": _serialize_user(user_row)})
