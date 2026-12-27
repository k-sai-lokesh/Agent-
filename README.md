# AgentIQ

**Multi-Agent Autonomous Data Analysis and Decision Engine**
*Think Beyond Data. Decide with Intelligence.*

Status: **Phase 1 (foundation)** is in place. Datasets, agents and analytics are not built yet.
See [docs/plan.md](docs/plan.md).

## Run with Docker (simplest)

In PowerShell, from the project folder, with Docker Desktop running:

```powershell
docker compose up --build
```

Open http://localhost:8080. Both rows under "System status" should say **Online**.

## Run for development (Windows)

Needs Python 3.11 or newer and Node.js 22.

**1. Settings and database**

```powershell
Copy-Item .env.example .env
docker compose up -d db
```

The Docker database listens on port **5433**, so it does not clash with a PostgreSQL
already installed on your computer.

To use your installed PostgreSQL instead, run this in `psql` or pgAdmin, one statement at a time:

```sql
CREATE ROLE agentiq LOGIN PASSWORD 'agentiq';
CREATE DATABASE agentiq OWNER agentiq;
```

Then change `5433` to `5432` in `DATABASE_URL` inside `.env`.

**2. Backend** (first terminal)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000
```

If PowerShell blocks the activation script, run
`Set-ExecutionPolicy -Scope Process Bypass` and activate again.

API documentation: http://localhost:8000/docs

**3. Frontend** (second terminal)

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

## Tests

```powershell
cd backend
$env:TEST_DATABASE_URL = "postgresql+psycopg://agentiq:agentiq@localhost:5433/agentiq"
pytest

cd ..\frontend
npm test
npm run build
```

Without `TEST_DATABASE_URL`, the one test that needs a real database is skipped.
