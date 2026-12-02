# DFIR-NEXUS — Kali Linux Installation & Execution Guide

## 1. System Prerequisites

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip nodejs npm postgresql redis-server \
  libimage-exiftool-perl sleuthkit yara tshark dc3dd libmagic1
```

## 2. Configure PostgreSQL & Redis

```bash
sudo systemctl enable --now postgresql redis-server

sudo -u postgres psql -c "CREATE USER dfir_user WITH PASSWORD 'dfir_secure_pass';"
sudo -u postgres psql -c "CREATE DATABASE dfir_nexus OWNER dfir_user;"
```

## 3. Configure Environment Variables

```bash
cp .env.example .env
# Generate a 256-bit JWT secret:
openssl rand -hex 32
# Edit .env and paste the generated JWT_SECRET_KEY
```

## 4. Backend Setup & Database Migrations

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Run Alembic migrations against PostgreSQL
alembic upgrade head

# Start FastAPI server
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 5. Start Celery Worker (New Terminal)

```bash
cd backend
source .venv/bin/activate
celery -A app.workers.celery_app:celery_app worker --loglevel=info --concurrency=4
```

## 6. Start React Frontend (New Terminal)

```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

Open `http://localhost:5173` in your browser. On first launch, DFIR-NEXUS detects zero users and displays the **Initialize Platform Administrator** screen.
