"""Authentication route decorators."""

from functools import wraps
from flask import jsonify, session


def login_required(view_func):
    """Ensure the request has an authenticated user session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return view_func(*args, **kwargs)

    return wrapped
