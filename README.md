# AgentIQ

**Multi-Agent Autonomous Data Analysis and Decision Engine**
*Think Beyond Data. Decide with Intelligence.*

Status: **Phases 1 and 2** (foundation, accounts and sign-in) are in place. Datasets, agents and
analytics are not built yet.
See [docs/plan.md](docs/plan.md).

## Run on Windows

Needs Python 3.11 or newer, Node.js 22 and PostgreSQL. Docker is not needed.

**1. Database and settings**

In pgAdmin (Query Tool) or `psql`, run these one statement at a time:

```sql
CREATE ROLE agentiq LOGIN CREATEDB PASSWORD 'agentiq';
CREATE DATABASE agentiq OWNER agentiq;
```

Then, in PowerShell from the project folder:

```powershell
Copy-Item .env.example .env
```

**2. Backend** (first terminal)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head    # creates or updates the database tables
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

## Optional: run with Docker

Only if Docker Desktop is installed: `docker compose up --build`, then open
http://localhost:8080. The Docker setup has not been run yet.

## Tests

```powershell
cd backend
$env:TEST_DATABASE_URL = "postgresql+psycopg://agentiq:agentiq@localhost:5432/agentiq_test"
pytest

cd ..\frontend
npm test
npm run build
```

Tests **erase tables**, so they refuse any database whose name does not end in `_test`. The test
database is created if it is missing. Without `TEST_DATABASE_URL`, database tests are skipped.

## API

Interactive documentation is at http://localhost:8000/docs.

| Method and path | Purpose | Sign-in needed |
|---|---|---|
| `POST /api/auth/register` | Create an account and sign in | No |
| `POST /api/auth/login` | Sign in | No |
| `POST /api/auth/logout` | End this session | Yes |
| `GET /api/auth/me` | Current user | Yes |
| `GET /api/auth/sessions` | Your active sessions | Yes |
| `DELETE /api/auth/sessions/{id}` | End one of your sessions | Yes |
| `GET /health`, `GET /ready` | Process and database status | No |
