# MediAssist AI — Phase 1 (First 20% Foundation)

**Project Title:** MediAssist AI: An Intelligent Medical Information and Prescription Understanding System  
**Current Milestone:** Phase 1 — First 20% Foundation (Working, Tested Base Architecture)

> **Medical Disclaimer:** MediAssist AI provides educational medical information only. It is **not** a substitute for professional medical diagnosis, prescription, or treatment. Always consult a qualified doctor or licensed pharmacist.

---

## Tech Stack (Zero-Cost & Local-First)

| Layer | Technology | Why Selected |
| :--- | :--- | :--- |
| Frontend | React 19 + Vite + Tailwind CSS v4 + Lucide Icons | Modern, fast, responsive, zero paid services |
| Routing | React Router DOM v7 | Protected SPA navigation between pages |
| Backend | Python 3.14 + Flask 3.1 + Flask-CORS | Lightweight, beginner-friendly REST API |
| Database | SQLite 3 (built into Python) | Zero setup, single local file, relational with foreign keys |
| Image Safety | Pillow 13 | Verifies real JPEG/PNG image bytes before saving |
| Optional OCR | Local Tesseract OCR (auto-detected) | Free offline OCR hook; zero fake/simulated text |

---

## What Is Completed in Phase 1 (20%)

1. **Project Foundation:** Modular Flask app factory + React/Vite frontend + Vite `/api` proxy + `.env.example` configs + JSON error handlers.
2. **Modern Healthcare Dashboard UI:** Responsive white and light-blue layout with collapsible mobile sidebar, welcome banner, live stats cards, module overview cards (clearly marking future modules as *Planned*), and recent activity feed.
3. **Authentication & Sessions:** Registration, login, logout, Werkzeug password hashing, input validation, `HttpOnly` signed session cookies, protected routes, and user audit logging.
4. **Medicine Information Foundation:** SQLite `medicines` table seeded with 12 verified sample common medicines, searchable by name/generic/purpose/uses and filterable by category, with full safety disclaimers.
5. **Prescription Upload Interface:** Upload JPG/JPEG/PNG (max 5 MB), client + server validation (extension, size, Pillow integrity check), safe UUID filename storage, owner-only preview serving, deletion, and honest local Tesseract OCR status check.

---

## Folder Structure

```text
MAIN PROJECT/
├── backend/
│   ├── app/
│   │   ├── __init__.py          # Flask app factory, CORS, DB init, error handlers
│   │   ├── config.py            # Environment-driven configuration
│   │   ├── database.py          # SQLite schema, connection helper, activity logger
│   │   ├── seed_data.py         # Idempotent seed of 12 sample medicines
│   │   ├── routes/              # Modular API blueprints
│   │   │   ├── health.py
│   │   │   ├── auth.py
│   │   │   ├── medicines.py
│   │   │   ├── prescriptions.py
│   │   │   └── dashboard.py
│   │   ├── services/
│   │   │   ├── file_service.py  # Pillow image validation & UUID storage
│   │   │   └── ocr_service.py   # Real Tesseract detection (no fake OCR)
│   │   └── utils/
│   │       ├── auth_decorators.py
│   │       └── validators.py
│   ├── instance/                # Created at runtime: mediassist.db
│   ├── uploads/                 # Created at runtime: stored prescription images
│   ├── .env.example
│   ├── requirements.txt
│   └── run.py
└── frontend/
    ├── src/
    │   ├── components/          # Layout, Sidebar, ModuleCard, DisclaimerBanner, ProtectedRoute
    │   ├── context/             # AuthContext (session state)
    │   ├── pages/               # Login, Register, Dashboard, Medicines, Prescriptions, Profile, Planned
    │   └── services/            # api.js (centralized fetch wrapper)
    ├── index.html
    ├── package.json
    └── vite.config.js
```

---

## How to Run Locally

### 1. Start the Backend (Flask)

Open a terminal inside `backend/`:

```powershell
cd "d:\MCA FILES\S4\MAIN PROJECT\backend"
.\venv\Scripts\python.exe run.py
```

The backend runs on `http://127.0.0.1:5000`. On first run, it automatically creates `instance/mediassist.db` and seeds the 12 sample medicines.

*(Optional: If setting up on a new machine, run `python -m venv venv` and `.\venv\Scripts\python.exe -m pip install -r requirements.txt`.)*

### 2. Start the Frontend (React + Vite)

Open a second terminal inside `frontend/`:

```powershell
cd "d:\MCA FILES\S4\MAIN PROJECT\frontend"
npm run dev
```

Open `http://localhost:5173` in your browser. Vite automatically proxies all `/api/*` requests to `http://127.0.0.1:5000`.

### 3. Optional: Enable Local Tesseract OCR

If you want to test basic printed-text OCR extraction locally:
1. Install Tesseract OCR for Windows (free, open-source).
2. Restart the Flask backend. MediAssist AI automatically detects `tesseract.exe` — no code changes needed!
3. Note: Handwritten prescriptions are difficult for basic Tesseract OCR. Any extracted text is explicitly flagged as **UNVERIFIED** and must be confirmed with a doctor or pharmacist.

---

## Database Tables (SQLite)

- `users` — Registered user accounts (`password_hash` only, never plain-text passwords)
- `medicines` — Starter verified medicine dataset (12 records)
- `uploaded_prescriptions` — Uploaded image metadata, owner FK, safe UUID filename, optional OCR status/text
- `user_activity` — Timestamped audit log of user actions (registration, login, searches, uploads, deletions)
