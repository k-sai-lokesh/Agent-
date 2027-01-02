# AgentIQ

**Multi-Agent Autonomous Data Analysis and Decision Engine**
*Think Beyond Data. Decide with Intelligence.*

Status: **Phases 1 to 6 and 8 to 11** are in place: accounts, CSV/Excel upload, data quality checks,
analysis tools with charts, prediction, forecasting, what-ifs, recommendations, document search,
and a LangGraph team of ten agents that answers typed questions and writes reports in PDF and Excel. With a Gemini key, Gemini can
read the question and summarise the results; without one, fixed rules read it. There is also a
dashboard, an agent monitor with live progress, and settings. It is not deployed online yet. See [docs/plan.md](docs/plan.md).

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
pip install -r requirements-optional.txt    # optional: adds XGBoost to the comparison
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

**Updating an existing copy?** After `git pull`, run `pip install -r requirements-dev.txt` and
`alembic upgrade head` in `backend`, and `npm ci` in `frontend`.

## Optional: turn on Gemini

1. Get a key from [Google AI Studio](https://aistudio.google.com/apikey).
2. In the `.env` file in the project folder, set `GEMINI_API_KEY=your-key`. Never commit `.env`
   or paste the key into a chat.
3. Check it, from `backend`: `.\.venv\Scripts\python.exe ..\scripts\check_gemini.py`
4. Restart the backend.

On Google's free tier, what you send may be used to improve its products and read by reviewers,
so do not use it with personal or confidential data. What is sent, and how the replies are
checked: [docs/phase-9-explained.md](docs/phase-9-explained.md).

## If Sign in says "Cannot reach the AgentIQ server"

The website is running but the backend is not. The landing page still works because it does
not call the backend.

1. Keep **two** terminals open: one for the backend (port 8000), one for the frontend (5173).
2. Start the backend and read its terminal for errors.
3. Open http://localhost:8000/ready. It should show `"database":"up"`.

### "An Application Control policy has blocked this file"

Windows Smart App Control can block new, unsigned compiled Python files. AgentIQ has pure-Python
fallbacks for the two seen so far and prints a warning when it uses one:

| Blocked | Used instead |
|---|---|
| `meteorjson` (inside LangGraph) | Python's `json` |
| `psycopg` (database driver) | `pg8000` |
| `Pillow` (loaded by the PDF library) | An empty stand-in; reports have no pictures |

The Windows notification can still appear and is harmless for these. If Windows blocks a
machine learning library, the app still starts; prediction says what it could not load. To list every file
Windows refuses to load, run this from `backend`:

```powershell
.\.venv\Scripts\python.exe ..\scripts\check_blocked.py
```

## Datasets

Sign in, open **Datasets**, and upload a `.csv`, `.tsv`, `.xlsx` or `.xls` file. Files in
[datasets/sample](datasets/sample) (invented data) are there to try. Each upload is checked for
quality; [how the score is worked out](docs/phase-4-explained.md).

Limits: 20 MB per file, 200,000 rows, 500 columns, 3 million cells, 20 worksheets, 50 datasets per
user. The size and dataset limits can be changed in `.env`. Uploaded files are kept in the
`storage` folder, which Git ignores.

## Documents

Open **Documents** to upload a PDF, Word, text or Markdown file (10 MB, 300 pages, 20 documents),
such as [the sample policy](datasets/sample/returns_policy.md). Then ask, on **Ask**, "What does
the refund policy say?". Only the text of a document is kept.

## Ask a question

Open **Ask**, pick a dataset and type a question, or click an example. A supervisor chooses which
agents to run; the page shows each step, the answer, tables and charts.

```mermaid
flowchart LR
  Q[Question] --> E[Data engineer] --> QA[Data quality] --> S[Supervisor]
  S --> D[Descriptive] --> P
  S --> G[Diagnostic] --> P
  S --> F[Predictive] --> P[Prescriptive] --> R[Supervisor review]
  S --> K[Research] --> P
  S -- nothing to run --> R
  R -. report asked for .-> V[Visualization] --> W[Report writer]
```

Only the agents a question needs do any work. It understands column names and words such as
"why", "top", "trend", "unusual", "forecast", "what if ... 10%" and "recommend".
[How it works](docs/phase-6-explained.md).

## Dashboard, agents and settings

The **Dashboard** counts what you have. **Agents** shows what each one has done, and **Ask** shows
them working while a question runs. **Settings** changes your name and password, signs out other
devices and can delete your account with all its data. [How it works](docs/phase-10-explained.md).

## Reports

Open **Reports**, pick a dataset and press **Make the report**. Or ask a question on **Ask** and
choose **Make a report**. Download it as PDF, Excel, CSV or JSON.
[How it works](docs/phase-11-explained.md).

## Predict

Open **Predict** and pick a dataset.

| Tab | What it does |
|---|---|
| Predict | Compares models on a column and tests the best on rows it has not seen |
| Forecast | Looks ahead by day, week, month or quarter |
| What if | Changes a number by a percentage and shows the effect |
| Recommend | Suggests actions, with the evidence for each |

Predictions and forecasts are saved. [How they work and their limits](docs/phase-8-explained.md).

## Analysis

Open **Analyze**, pick a dataset and a tool, check the choices and press **Run analysis**.

| What happened? | Why did it happen? |
|---|---|
| Summary statistics | Compare two periods |
| Distribution | Correlation |
| Group and rank | Unusual values |
| Trend over time | Test group differences |

Every number is calculated from your file by ordinary code, never by a language model.
[How each tool works](docs/phase-5-explained.md).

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
| `PATCH /api/auth/me` | Change your name (`full_name`) | Yes |
| `POST /api/auth/password` | Change password (`current_password`, `new_password`) | Yes |
| `POST /api/auth/delete-account` | Delete your account and data (`password`) | Yes |
| `GET /api/auth/sessions` | Your active sessions | Yes |
| `DELETE /api/auth/sessions/{id}` | End one of your sessions | Yes |
| `POST /api/datasets/upload` | Upload a file (form fields `file`, `header`) | Yes |
| `GET /api/datasets` | Your datasets (`search`, `file_type`, `page`, `page_size`) | Yes |
| `GET /api/datasets/{id}` | One dataset and its worksheets | Yes |
| `GET /api/datasets/{id}/schema` | Column types, missing and distinct counts (`sheet`) | Yes |
| `GET /api/datasets/{id}/preview` | First rows (`sheet`, `limit`) | Yes |
| `GET /api/datasets/{id}/quality` | The saved quality report | Yes |
| `POST /api/datasets/{id}/profile` | Check quality again and save it | Yes |
| `DELETE /api/datasets/{id}` | Delete a dataset and its file | Yes |
| `GET /api/analytics/tools` | The allowed analysis tools and their inputs | Yes |
| `POST /api/analytics/run` | Run one tool on one of your datasets | Yes |
| `GET /api/predictions/targets` | Columns that can be predicted (`dataset_id`, `sheet`) | Yes |
| `POST /api/predictions/train` | Train, test and save (`dataset_id`, `sheet`, `params`) | Yes |
| `POST /api/predictions/forecast` | Forecast and save (`dataset_id`, `sheet`, `params`) | Yes |
| `GET /api/predictions/models` | Your saved models (`dataset_id`, `page`, `page_size`) | Yes |
| `GET /api/predictions/models/{id}/evaluation` | One saved result with every score | Yes |
| `GET /api/agents` | The ten agents and which are built | Yes |
| `GET /api/agents/status` | Each agent with your counts and its latest steps | Yes |
| `GET /api/agents/llm` | Whether Gemini is set up (never the key) | Yes |
| `GET /api/agents/suggestions` | Example questions for a dataset (`dataset_id`, `sheet`) | Yes |
| `POST /api/agents/execute` | Ask a question (`dataset_id`, `sheet`, `question`, `use_gemini`) | Yes |
| `POST /api/agents/execute/stream` | The same, with live progress (Server-Sent Events) | Yes |
| `GET /api/agents/executions` | Your earlier questions (`dataset_id`, `page`, `page_size`) | Yes |
| `GET /api/agents/executions/{id}` | One answer with its agent steps | Yes |
| `GET /api/documents` | Your documents | Yes |
| `POST /api/documents/upload` | Upload a document (form fields `file`, `use_gemini`) | Yes |
| `POST /api/documents/search` | Find passages (`query`, `use_gemini`) | Yes |
| `DELETE /api/documents/{id}` | Delete a document | Yes |
| `POST /api/reports/generate` | Make a report from `run_id`, or from `dataset_id` and `sheet` | Yes |
| `GET /api/reports` | Your reports (`search`, `dataset_id`, `page`, `page_size`) | Yes |
| `GET /api/reports/{id}` | One report's content | Yes |
| `GET /api/reports/{id}/download` | As a file (`format`: `pdf`, `xlsx`, `csv`, `json`) | Yes |
| `DELETE /api/reports/{id}` | Delete a report | Yes |
| `GET /api/dashboard` | Your totals and recent activity (`utc_offset` in minutes) | Yes |
| `GET /health`, `GET /ready` | Process and database status | No |
