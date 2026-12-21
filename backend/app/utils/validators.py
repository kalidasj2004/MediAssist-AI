"""Input validation helpers for authentication and API payloads."""

import re

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def validate_registration(full_name: str, email: str, password: str) -> str | None:
    """Validate registration fields. Returns an error message or None if valid."""
    name = (full_name or "").strip()
    mail = (email or "").strip().lower()
    pwd = password or ""

    if len(name) < 2:
        return "Full name must be at least 2 characters long."
    if len(name) > 100:
        return "Full name must be under 100 characters."
    if not EMAIL_REGEX.match(mail):
        return "Please enter a valid email address."
    if len(pwd) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", pwd) or not re.search(r"\d", pwd):
        return "Password must include at least one letter and one number."
    return None


def validate_login(email: str, password: str) -> str | None:
    """Validate login fields. Returns an error message or None if valid."""
    mail = (email or "").strip().lower()
    pwd = password or ""
    if not EMAIL_REGEX.match(mail):
        return "Please enter a valid email address."
    if not pwd:
        return "Password is required."
    return None
