# ForenSight AI

**A Secure and Explainable AI-Assisted Digital Forensics Framework for Image, Video, and Document Evidence**

> *Preserve Evidence. Explain Findings.*

ForenSight AI is a fully local MVP digital forensics investigation platform built for Windows 11. It enables investigators to ingest digital evidence (`JPG`, `JPEG`, `PNG`, `MP4`, `PDF`), verify integrity with real **SHA-256** hashing, store originals encrypted at rest using **AES-256-GCM**, run deterministic **rule-based forensic analyses**, inspect explainable findings in a three-panel workspace, track an append-only chain-of-custody audit log, and generate downloadable PDF reports with **ReportLab**.

No paid APIs, cloud services, or external AI keys are required.

---

## Project Structure

```
ForenSight-AI/
├── frontend/                  # React + Vite + TypeScript + Tailwind CSS
│   └── src/
│       ├── components/        # Upload modal, Compare modal, Toast, Confirm dialog, Logo
│       ├── layouts/           # Collapsible sidebar & top bar with backend health
│       ├── pages/             # Dashboard, Evidence Vault, Analysis Workspace, Audit Logs, Reports
│       ├── services/          # Axios API client
│       ├── types/             # TypeScript interfaces
│       └── utils/             # Formatters & badge helpers
├── backend/                   # FastAPI + SQLAlchemy + SQLite
│   ├── app/
│   │   ├── analysis/          # Image (Pillow/OpenCV/ELA), Video (OpenCV), Document (PyMuPDF)
│   │   ├── database/          # SQLite engine & WAL session setup
│   │   ├── models/            # SQLAlchemy ORM entities & Pydantic schemas
│   │   ├── reporting/         # ReportLab PDF report generator
│   │   ├── routes/            # REST API endpoints
│   │   ├── security/          # SHA-256, AES-256-GCM key manager, magic-byte validation
│   │   └── services/          # Evidence lifecycle & append-only audit logger
│   ├── tests/                 # Automated pytest suite
│   ├── main.py                # FastAPI entrypoint
│   ├── requirements.txt
│   └── .env.example
├── .gitignore
├── start.bat                  # Single-click Windows launcher
└── README.md
```

---

## Prerequisites (Windows 11)

- **Python** 3.11 – 3.13
- **Node.js** 18+ (LTS recommended) and **npm**

---

## Installation Instructions (Windows PowerShell)

1. **Navigate to the project folder:**
   ```powershell
   cd "ForenSight-AI"
   ```

2. **Set up the Backend:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   copy .env.example .env
   cd ..
   ```

3. **Set up the Frontend:**
   ```powershell
   cd frontend
   npm install
   cd ..
   ```

---

## Running the Application

### Option 1: Single Startup Script (Recommended)
Double-click `start.bat` (or run `.\start.bat` from PowerShell). It starts both the FastAPI backend (`http://127.0.0.1:8000`) and the Vite frontend (`http://127.0.0.1:5173`) and opens your browser automatically.

### Option 2: Manual Startup (Two Terminals)

**Terminal 1 — Backend:**
```powershell
cd ForenSight-AI\backend
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend:**
```powershell
cd ForenSight-AI\frontend
npm run dev -- --host 127.0.0.1 --port 5173
```

Open **`http://127.0.0.1:5173`** in your browser. Interactive API docs are available at `http://127.0.0.1:8000/docs`.

---

## Running Automated Backend Tests

```powershell
cd ForenSight-AI\backend
.\.venv\Scripts\python.exe -m pytest tests/test_forensight.py -v
```

Tests run in an isolated temporary directory using synthetic sample JPEG, PNG, MP4, and PDF files and verify:
- Evidence ingestion & magic-byte validation (unsupported/spoofed rejection)
- Duplicate SHA-256 detection within the same case (preserving separate records)
- AES-256-GCM encryption/decryption, unique nonces, key persistence & tamper detection
- Integrity verification & external file comparison
- Image (EXIF + JPEG ELA + PNG limitation), Video (OpenCV sampling/scene change), and PDF (PyMuPDF metadata/text/fonts) analyses
- Findings review workflow, investigator notes, append-only audit logs, CSV export, and ReportLab PDF generation.

---

## Security & Scope Notes

- **Workspace Mode:** Local single-investigator demonstration workspace (no fake frontend-only login).
- **Key Management:** A persistent 256-bit AES-GCM master key is generated once at `backend/keys/master.key` (separate from encrypted evidence in `backend/storage/encrypted_evidence/`) and excluded from Git via `.gitignore`. You may also supply `FORENSIGHT_MASTER_KEY_B64` via `.env`.
- **Rule-Based Findings:** All automated findings in this MVP are deterministic, rule-based forensic indicators. No trained deepfake or manipulation classifier is active, and no fake AI confidence scores are produced. A modular `ForensicAIModelAdapter` interface is provided in `backend/app/analysis/base.py` for future PyTorch / Grad-CAM++ research integration.
- **Disclaimer:** Automated findings are investigative indicators and require independent human verification.
