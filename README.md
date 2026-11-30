# KrishiSathi — Multilingual Voice-Based Farming Assistant & Expense Manager

KrishiSathi is a full-stack **React + Vite** and **FastAPI + SQLite** application that helps farmers record fertilizer purchases, farm investments, and field activities, ask agricultural questions, and review expense analytics in **Kannada (`kn`)**, **Hindi (`hi`)**, and **English (`en`)**.

---

## Features

- **Multilingual Voice & Text Input (`kn`, `hi`, `en`)**
  - Uses the browser Web Speech API (`kn-IN`, `hi-IN`, `en-IN`) when available, with automatic fallback to audio recording + backend transcription (`/transcribe`).
  - Recognizes speech into an editable text field for review before submission, with full typing fallback if microphone access is unavailable or denied.
- **AI Intent Classification & Record Extraction (`/assistant/command`)**
  - Distinguishes between **logging a record** (e.g., *"I purchased 3 bags of urea for 900 rupees each."*), **querying saved expenses/activities** (e.g., *"How much have I spent on fertilizer this month?"*), and **general farming Q&A** with follow-up conversation context.
  - Displays a confirmation & editing dialog before saving extracted records to SQLite.
  - Reads confirmations and AI answers aloud using device speech synthesis, with replay, pause/resume, stop, and **Correct details** controls.
- **Fertilizer Tracker**
  - Register farmers (name, optional farmer ID, village, district) and log fertilizer applications with server-calculated totals (`quantity × price_per_unit`).
- **My Records**
  - Manage **All Farming Expenses** (fertilizer, pesticide, seeds, labour, tractor, irrigation, other), **Field Activities** (sowing, watering, spraying, harvesting, fertilizing, weeding, ploughing, other), and the **Fertilizer Tracker Log** with filters, inline editing, and deletion.
- **Dashboard & Analytics**
  - Computes real-time totals directly from persisted SQLite records: Total Farming Investment, Fertilizer/Pesticide/Labour/Other Field Expenses, Investment per Acre, Category Breakdown, Crop-wise Expenses, and Monthly Expense Reports.

---

## Architecture

```text
krishisathi/
├── backend/
│   ├── app/
│   │   ├── api/routes.py             # FastAPI REST endpoints
│   │   ├── core/config.py            # Environment & OpenAI-compatible settings
│   │   ├── db/
│   │   │   ├── session.py            # SQLite connection & path handling
│   │   │   └── repository.py         # Schema init, CRUD, batch save & analytics
│   │   ├── services/
│   │   │   ├── assistant.py          # Multilingual Q&A adapter
│   │   │   ├── transcription.py      # Audio transcription adapter
│   │   │   └── voice_records.py      # Intent classification, extraction & queries
│   │   ├── main.py                   # FastAPI app, CORS & lifespan
│   │   └── schemas.py                # Pydantic request/response validation
│   ├── tests/test_api.py             # Automated API & DB tests
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── api/                      # Fetch clients for assistant, health & records
│   │   ├── audio/voices.js           # Speech recognition & synthesis helpers
│   │   ├── components/               # Conversation, Composer, ConfirmDialog, Tracker, MyRecords, Dashboard
│   │   ├── hooks/                    # useSpeechRecognition & useSpeechSynthesis
│   │   ├── App.jsx
│   │   ├── i18n.js & fertilizerI18n.js
│   │   └── styles.css
│   ├── tests/speech.test.js          # Frontend unit tests
│   ├── Dockerfile                    # Multi-stage Vite build + Nginx
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
├── .dockerignore
└── .gitignore
```

---

## Screenshots

> Add application screenshots to `docs/screenshots/` and link them here before publishing:
> - **AI Assistant & Voice Confirmation**: `![AI Assistant](docs/screenshots/assistant.png)`
> - **My Records (Expenses & Field Activities)**: `![My Records](docs/screenshots/my-records.png)`
> - **Farming Investment Dashboard**: `![Dashboard](docs/screenshots/dashboard.png)`

---

## Local Development Setup (Windows PowerShell)

### Prerequisites
- **Node.js 20+** and `npm`
- **Python 3.11+**
- An OpenAI or OpenAI-compatible API key (e.g., OpenAI or Groq)

### 1. Start the Backend
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit backend\.env and set OPENAI_API_KEY (and OPENAI_BASE_URL / OPENAI_MODEL if using Groq or another compatible provider)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- API base URL: `http://127.0.0.1:8000`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Start the Frontend
```powershell
cd frontend
npm.cmd install
npm.cmd run dev -- --host 127.0.0.1
```
- Frontend URL: `http://127.0.0.1:5173`
- Note: Use `npm.cmd` in PowerShell if script execution policy blocks `npm.ps1`.

---

## Docker Setup

1. Ensure `backend/.env` (or root `.env` copied from `.env.example`) has your `OPENAI_API_KEY`.
2. Build and start both services:
```powershell
docker compose up --build
```
- Frontend (Nginx): `http://localhost:5173`
- Backend (FastAPI): `http://localhost:8000`
- SQLite database is persisted in the named Docker volume `sqlite_data` at `/data/krishisathi.db`.

---

## REST API Reference

| Method & Path | Description |
|---|---|
| `GET /health` | Backend health check |
| `POST /ask` | General farming Q&A (`question`, `language`, optional `conversation_id`) |
| `POST /assistant/command` | Unified voice/text command (`text`, `language`, optional `conversation_id`, `local_date`) returning `record` drafts, `query` summary, or `question` answer |
| `POST /transcribe` | Multipart audio upload (`audio`, `language`) returning transcribed text |
| `GET /conversations`, `GET /conversations/{id}` | List and retrieve saved chat conversations |
| `GET\|POST /farmers`, `GET\|PUT\|DELETE /farmers/{id}` | Manage registered farmers |
| `GET\|POST /fertilizer-records`, `GET\|PUT\|DELETE /fertilizer-records/{id}` | Manage fertilizer tracker records |
| `GET\|POST /expenses`, `PUT\|DELETE /expenses/{id}` | Manage all farming expenses (supports `category`, `crop`, `village`, `farmer`, `date_from`, `date_to` filters) |
| `GET\|POST /activities`, `PUT\|DELETE /activities/{id}` | Manage field activities (supports `activity_type`, `crop`, `village`, `farmer`, `date_from`, `date_to` filters) |
| `POST /records/batch` | Atomically save confirmed expenses and field activities and return localized confirmation text |
| `GET /reports/fertilizer` | Fertilizer tracker aggregates |
| `GET /reports/farming` | Full farming investment dashboard aggregates |

---

## Running Tests

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests
```

### Frontend
```powershell
cd frontend
npm.cmd test
npm.cmd run build
```

---

## Production Deployment Guide

### Environment Variables
- **Backend** (keep secret on the server; never expose in frontend):
  - `OPENAI_API_KEY`: API key for your LLM/transcription provider
  - `OPENAI_BASE_URL`: Optional OpenAI-compatible base URL (auto-detects Groq when key starts with `gsk_`)
  - `OPENAI_MODEL`: Chat/responses model name
  - `OPENAI_TRANSCRIPTION_MODEL`: Audio transcription model name
  - `DATABASE_URL`: `sqlite:////data/krishisathi.db` (pointing to a persistent volume)
  - `CORS_ORIGINS`: Comma-separated production frontend URL(s), e.g. `https://krishisathi.example.com`
- **Frontend** (baked at Vite build time):
  - `VITE_API_BASE_URL`: Public HTTPS URL of your deployed FastAPI backend

### Deployment Steps
1. **Backend (e.g., Render, Railway, Fly.io, or a VPS with Docker)**:
   - Deploy `backend/Dockerfile` with a persistent disk/volume mounted at `/data`.
   - Set `DATABASE_URL=sqlite:////data/krishisathi.db`, `OPENAI_API_KEY`, and `CORS_ORIGINS`.
   - Verify `GET https://<backend-domain>/health` returns `{"status":"ok"}`.
2. **Frontend (e.g., Vercel, Netlify, Cloudflare Pages, or Nginx via `frontend/Dockerfile`)**:
   - Build `frontend/` with `VITE_API_BASE_URL=https://<backend-domain>`.
   - Configure SPA fallback to `index.html` (already included in `frontend/nginx.conf`).

### Platform Limitations & Notes
- **HTTPS Required for Microphone**: Browsers block `getUserMedia` and Web Speech API on non-HTTPS origins (except `localhost` / `127.0.0.1`). Production deployments must use HTTPS.
- **Persistent Storage for SQLite**: Serverless platforms (e.g., Vercel Functions, AWS Lambda) and ephemeral container tiers lose local SQLite files on restart. Always attach a persistent volume (or migrate to PostgreSQL for multi-instance horizontal scaling).
- **Device TTS Voices**: Automatic spoken output depends on Kannada (`kn-IN`), Hindi (`hi-IN`), and English (`en-IN`) voices installed on the user's OS/browser.
