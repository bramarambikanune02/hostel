# HostelOS AI — Agentic AI Hostel Complaint Management System

A full-stack, role-based, hackathon-ready **Agentic AI Hostel Complaint Management System** built with a **hybrid AI + deterministic automation** architecture.

## Architecture Overview

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, Lucide Icons
- **Backend**: Python (Starlette / Uvicorn) REST API with backend-enforced RBAC, scrypt password hashing, hashed session tokens, magic-byte file upload validation, and background SLA monitoring scheduler
- **Database**: Relational SQLite (zero-setup local default with 18 tables, foreign keys, transactions, WAL mode) + production PostgreSQL migration script at `backend/migrations/001_initial_postgres.sql`
- **Agentic AI Engine** (`backend/ai_engine.py` + `backend/agent_workflow.py`):
  - **Live LLM mode** (Google Gemini or OpenAI REST API via env var) with **clearly labelled Local Hybrid Demo Mode** when no API key is configured
  - **Multilingual NLU**: English, **Telugu** (script & Tanglish), and **Hindi** (Devanagari & Hinglish)
  - **Deterministic Safety Rules**: Never allows an LLM to downgrade critical electrical, fire, gas, medical, lift trapping, harassment, ragging, or food contamination hazards
  - **Semantic Duplicate Detection**: `scikit-learn` TF-IDF + char n-gram cosine similarity with location/category boosting — links related complaints into shared incidents without deleting any student's ticket
  - **9-Step Stateful Workflow**: Intake → Understand → Classify → Deduplicate → Route → Execute → Monitor → Escalate → Report, executed strictly through validated backend tools with persisted step-by-step execution traces
  - **AI Recurring Insights**: Detects recurring block/floor hotspots, SLA bottlenecks, and shared incident clusters from real database records

## AI vs Deterministic Automation

| Capability | Layer |
| --- | --- |
| Free-text understanding, multilingual NLU, location extraction | AI Intelligence |
| Category, subcategory & context urgency classification | AI + Deterministic Safety Rules |
| Semantic duplicate detection & incident clustering | AI (TF-IDF Vector Embeddings) |
| Recurring hostel hotspot insights | Database Analytics + Pattern Engine |
| Saving complaints, validated routing, SLA timers, auto-escalation, notifications, audit logs, RBAC | Deterministic Backend Automation |

## Quick Start

### 1. Start Backend API (port 8000)

```bash
cd backend
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

> Install dependencies if using a fresh Python environment: `pip install -r backend/requirements.txt`

### 2. Start Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev
```

Or serve the production-built frontend directly from the backend:

```bash
cd frontend && npm run build
cd ../backend && python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000** (or **http://localhost:5173** in dev mode).

## Development Demo Accounts

> **Development Only (`SEED_DEMO_DATA=true`)** — never use default credentials in production.

| Role | Email | Password |
| --- | --- | --- |
| Warden | `warden@hostelos.demo` | `Warden@123` |
| Maintenance Head | `maintenance@hostelos.demo` | `Admin@123` |
| Electrical Supervisor | `electrical@hostelos.demo` | `Admin@123` |
| Mess Manager | `mess@hostelos.demo` | `Admin@123` |
| Housekeeping Head | `housekeeping@hostelos.demo` | `Admin@123` |
| IT/Network Admin | `it@hostelos.demo` | `Admin@123` |
| Security Head | `security@hostelos.demo` | `Admin@123` |
| Student (Block B, 204) | `aarav@hostelos.demo` | `Student@123` |
| Student (Block B, 206, Telugu) | `ananya@hostelos.demo` | `Student@123` |
| Student (Block A, 105) | `kavya@hostelos.demo` | `Student@123` |

## Safety, Privacy & Honest Disclosure

- **Emergency SOS** bypasses the AI queue completely and alerts the Warden and Security Head inside the app immediately. Accidental cancellations preserve the original alert and audit trail without auto-punishing students.
- **External services disclosure**: The app does **not** automatically dial external emergency services (`112`/`101`/`108`). Email, SMS, and WhatsApp notification providers are honestly shown as **Not Configured** unless real credentials are set in `.env`.
- **Confidential Personal Complaints** (harassment, ragging, bullying, roommate conflict, privacy, safety) are isolated at the backend API layer — accessible strictly to the Warden Office. AI never makes disciplinary decisions or medical diagnoses.

## End-to-End Verification

Run the automated backend E2E verification suite:

```bash
python backend/test_e2e.py
```
