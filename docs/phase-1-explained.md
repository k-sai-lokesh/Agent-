# Phase 1 explained (interview notes)

## How a status check travels

```text
App.tsx -> useSystemStatus -> services/api.ts
        -> Vite proxy (development) or Nginx (Docker)
        -> FastAPI: api/health.py -> database/session.py -> PostgreSQL
```

## What each part does

| File | Job |
|---|---|
| `backend/app/main.py` | Builds the app: request logging, error handling, CORS, routers |
| `backend/app/core/config.py` | Reads settings from environment variables and `.env` |
| `backend/app/core/logging.py` | Writes each log line as JSON |
| `backend/app/database/session.py` | Creates the database engine and checks the connection |
| `backend/app/api/health.py` | `/health` and `/ready` |
| `frontend/src/services/api.ts` | The only place that makes HTTP calls |
| `frontend/src/hooks/useSystemStatus.ts` | Fetches and refreshes status with TanStack Query |
| `docker-compose.yml` | Starts database, then backend, then frontend |

## Questions you may be asked

**Why both `/health` and `/ready`?**
`/health` says the process is alive. `/ready` says it can do work, which needs the database.
If the database is down, restarting the API will not help, so the two must be separate.

**Why an application factory (`create_app`)?**
All setup lives in one function, so the app is assembled the same way everywhere.

**What is CORS here?**
The browser blocks a page on one origin from reading another origin's API unless the API
allows it. Only `FRONTEND_URL` is allowed.

**How are errors kept safe?**
The full traceback goes to the log. The client gets a generic message and a `request_id`
that finds the matching log line.

**Why a proxy?**
The browser sees one origin, so the frontend code has no hardcoded backend address.

## A real bug found while testing

`/ready` returned 500 against a real database, although the other tests passed.

- **Cause:** the database was created with `SQL_ASCII` encoding. The driver then returns
  bytes instead of text, and SQLAlchemy crashed while connecting.
- **Fix:** request `client_encoding=utf8` in `build_engine`.
- **Lesson:** a fake database in tests would not have found this.
