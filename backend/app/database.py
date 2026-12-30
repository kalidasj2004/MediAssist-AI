"""SQLite database connection, schema initialization, migrations, and activity logging."""

import sqlite3
from pathlib import Path
from flask import current_app, g


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    generic_name TEXT NOT NULL,
    brand_names TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL,
    dosage_forms TEXT NOT NULL DEFAULT '',
    general_purpose TEXT NOT NULL,
    common_uses TEXT NOT NULL,
    mechanism_of_action TEXT NOT NULL DEFAULT '',
    side_effects TEXT NOT NULL,
    precautions TEXT NOT NULL,
    contraindications TEXT NOT NULL DEFAULT '',
    drug_interactions TEXT NOT NULL DEFAULT '',
    storage_info TEXT NOT NULL DEFAULT '',
    disclaimer TEXT NOT NULL,
    source_note TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS uploaded_prescriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL UNIQUE,
    file_path TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    image_width INTEGER,
    image_height INTEGER,
    status TEXT NOT NULL DEFAULT 'uploaded',
    ocr_status TEXT NOT NULL DEFAULT 'not_run',
    ocr_text TEXT,
    notes TEXT,
    uploaded_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    description TEXT NOT NULL,
    entity_type TEXT,
    entity_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS medical_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    report_date TEXT,
    lab_name TEXT,
    patient_age INTEGER,
    patient_sex TEXT,
    fasting_status TEXT,
    notes TEXT,
    total_tests INTEGER NOT NULL DEFAULT 0,
    normal_count INTEGER NOT NULL DEFAULT 0,
    above_count INTEGER NOT NULL DEFAULT 0,
    below_count INTEGER NOT NULL DEFAULT 0,
    verification_count INTEGER NOT NULL DEFAULT 0,
    critical_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS medical_report_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL,
    test_name TEXT NOT NULL,
    value_raw TEXT,
    value_num REAL,
    unit TEXT,
    ref_low REAL,
    ref_high REAL,
    ref_text TEXT,
    comparison_status TEXT NOT NULL,
    alert_level TEXT NOT NULL,
    direction TEXT,
    needs_verification INTEGER NOT NULL DEFAULT 0,
    guidance_json TEXT,
    FOREIGN KEY (report_id) REFERENCES medical_reports (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prescription_medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prescription_id INTEGER NOT NULL,
    medicine_name TEXT NOT NULL,
    raw_text TEXT NOT NULL DEFAULT '',
    strength TEXT NOT NULL DEFAULT '',
    dosage TEXT NOT NULL DEFAULT '',
    frequency TEXT NOT NULL DEFAULT '',
    duration TEXT NOT NULL DEFAULT '',
    instructions TEXT NOT NULL DEFAULT '',
    matched_medicine_id INTEGER,
    matched_medicine_name TEXT,
    suggestions_json TEXT,
    confidence_score REAL,
    confidence_label TEXT NOT NULL DEFAULT 'uncertain',
    verified INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (prescription_id) REFERENCES uploaded_prescriptions (id) ON DELETE CASCADE,
    FOREIGN KEY (matched_medicine_id) REFERENCES medicines (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_medicines_name ON medicines (name);
CREATE INDEX IF NOT EXISTS idx_medicines_generic ON medicines (generic_name);
CREATE INDEX IF NOT EXISTS idx_medicines_category ON medicines (category);
CREATE INDEX IF NOT EXISTS idx_prescriptions_user ON uploaded_prescriptions (user_id, uploaded_at DESC);
CREATE INDEX IF NOT EXISTS idx_rx_meds_rx ON prescription_medicines (prescription_id);
CREATE INDEX IF NOT EXISTS idx_activity_user ON user_activity (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_reports_user ON medical_reports (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_report_results_report ON medical_report_results (report_id);
"""

# Safe additive columns for existing SQLite databases created before expansion
MEDICINE_EXTRA_COLUMNS = [
    ("brand_names", "TEXT NOT NULL DEFAULT ''"),
    ("dosage_forms", "TEXT NOT NULL DEFAULT ''"),
    ("mechanism_of_action", "TEXT NOT NULL DEFAULT ''"),
    ("contraindications", "TEXT NOT NULL DEFAULT ''"),
    ("drug_interactions", "TEXT NOT NULL DEFAULT ''"),
    ("storage_info", "TEXT NOT NULL DEFAULT ''"),
]


# Safe additive columns for medical_reports created before automated upload support
REPORT_EXTRA_COLUMNS = [
    ("original_filename", "TEXT"),
    ("stored_filename", "TEXT"),
    ("file_path", "TEXT"),
    ("mime_type", "TEXT"),
    ("file_size_bytes", "INTEGER"),
    ("extraction_method", "TEXT"),
    ("extraction_status", "TEXT"),
    ("extraction_message", "TEXT"),
    ("raw_extracted_text", "TEXT"),
]

REPORT_RESULT_EXTRA_COLUMNS = [
    ("confidence", "TEXT NOT NULL DEFAULT 'medium'"),
    ("lab_flag", "TEXT"),
]

PRESCRIPTION_EXTRA_COLUMNS = [
    ("prescription_type", "TEXT NOT NULL DEFAULT 'digital'"),
    ("prescription_date", "TEXT"),
    ("doctor_name", "TEXT"),
    ("patient_name", "TEXT"),
    ("extraction_method", "TEXT"),
    ("detected_type", "TEXT"),
    ("detected_type_reason", "TEXT"),
    ("preprocessed_filename", "TEXT"),
    ("preprocessed_path", "TEXT"),
    ("avg_confidence", "REAL"),
]

PRESCRIPTION_MED_EXTRA_COLUMNS = [
    ("raw_text", "TEXT NOT NULL DEFAULT ''"),
    ("suggestions_json", "TEXT"),
    ("confidence_score", "REAL"),
    ("confidence_label", "TEXT NOT NULL DEFAULT 'uncertain'"),
    ("online_lookup_json", "TEXT"),
]

ONLINE_CACHE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS online_medicine_cache (
    cache_key TEXT PRIMARY KEY,
    query_text TEXT NOT NULL,
    strength TEXT NOT NULL DEFAULT '',
    dosage_form TEXT NOT NULL DEFAULT '',
    result_json TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    fetched_at TEXT NOT NULL DEFAULT (datetime('now')),
    expires_at TEXT NOT NULL
);
"""


def _ensure_table_columns(conn: sqlite3.Connection, table: str, columns: list[tuple[str, str]]) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    for col_name, col_def in columns:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")


def _ensure_medicine_columns(conn: sqlite3.Connection) -> None:
    """Safely add new columns to existing SQLite tables if missing."""
    _ensure_table_columns(conn, "medicines", MEDICINE_EXTRA_COLUMNS)
    _ensure_table_columns(conn, "medical_reports", REPORT_EXTRA_COLUMNS)
    _ensure_table_columns(conn, "medical_report_results", REPORT_RESULT_EXTRA_COLUMNS)
    _ensure_table_columns(conn, "uploaded_prescriptions", PRESCRIPTION_EXTRA_COLUMNS)
    _ensure_table_columns(conn, "prescription_medicines", PRESCRIPTION_MED_EXTRA_COLUMNS)
    conn.execute(ONLINE_CACHE_TABLE_SQL)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_medicines_generic ON medicines (generic_name)"
    )


def get_db() -> sqlite3.Connection:
    """Return a per-request SQLite connection with row dictionary access."""
    if "db" not in g:
        db_path = Path(current_app.config["DATABASE_PATH"])
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_error=None) -> None:
    """Close the per-request SQLite connection if open."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app) -> None:
    """Create database tables, apply safe migrations, and seed the medicine catalog."""
    db_path = Path(app.config["DATABASE_PATH"])
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(SCHEMA_SQL)
        _ensure_medicine_columns(conn)
        from app.seed_data import seed_medicines

        seed_medicines(conn)
        conn.commit()
    finally:
        conn.close()


def log_activity(
    user_id: int,
    action_type: str,
    description: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> None:
    """Record a user action in the user_activity table."""
    db = get_db()
    db.execute(
        """
        INSERT INTO user_activity (user_id, action_type, description, entity_type, entity_id)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, action_type, description, entity_type, entity_id),
    )
    db.commit()
