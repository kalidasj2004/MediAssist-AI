"""Application configuration loaded from environment variables."""

import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration for MediAssist AI Flask backend."""

    SECRET_KEY = os.getenv(
        "SECRET_KEY",
        "mediassist-dev-secret-key-change-before-production",
    )

    # SQLite database path (inside backend/instance/ by default)
    DATABASE_PATH = str(
        (BASE_DIR / os.getenv("DATABASE_PATH", "instance/mediassist.db")).resolve()
    )

    # Prescription upload storage and limits
    UPLOAD_FOLDER = str(
        (BASE_DIR / os.getenv("UPLOAD_FOLDER", "uploads")).resolve()
    )
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}

    # CORS allowed origins for direct browser requests
    FRONTEND_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "FRONTEND_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]

    # Session cookie security settings
    SESSION_COOKIE_NAME = "mediassist_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)

    # Runtime port
    PORT = int(os.getenv("PORT", "5000"))
