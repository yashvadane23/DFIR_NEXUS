# DFIR-NEXUS — Windows Installation & Execution Guide

## 1. Prerequisites

- Python 3.11+ (tested on Python 3.13)
- Node.js 20+ & npm
- Optional for production mode: PostgreSQL 16, Redis (via Docker Desktop or Memurai/WSL2), ExifTool (`exiftool.exe` added to `PATH`)

## 2. Configure Environment

```powershell
Copy-Item .env.example .env
```

For quick local development on Windows without PostgreSQL/Redis installed locally, you can set in `.env`:
```env
DATABASE_URL=sqlite:///./dfir_nexus.db
CELERY_TASK_ALWAYS_EAGER=true
```
Or run PostgreSQL + Redis via `docker compose up -d postgres redis`.

## 3. Backend Setup & Run

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# Apply database migrations
.\.venv\Scripts\alembic.exe upgrade head

# Start FastAPI backend
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 4. Frontend Setup & Run (New PowerShell Terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser to create your initial Administrator account and begin investigations.

## 5. Running Automated Tests

```powershell
# Backend tests
cd backend
.\.venv\Scripts\pytest.exe -v

# Frontend tests & production build
cd ..\frontend
npm test
npm run build
```
