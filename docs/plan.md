# Build plan

Target: a working demo by about **10 January 2027**, on a free public link.

Each phase adds its own screen as it goes, so there is always something to show.

| Phase | Content | Status |
|---|---|---|
| 1 | Foundation: FastAPI, React, PostgreSQL, Docker files, tests | Done (containers not yet run) |
| 2 | Users, login, database migrations, data isolation | Done |
| 3 | CSV and Excel upload, safe storage, DatasetLoader | Done |
| 4 | Profiling and data quality score | Done |
| 5 | Allowlisted analytics tools, Analyze page with charts | Done |
| 6 | LangGraph state, supervisor, routing, execution trace, Ask page | Done |
| 7 | Descriptive and diagnostic agents, analytics workspace | Mostly done in 6 |
| 8 | Predictive and prescriptive agents, what-if, Predict page | Done |
| 9 | Gemini planning, document search (RAG) | Done (not yet run against Google itself) |
| 10 | Dashboard, agent monitor, live progress, settings | Done |
| 11 | Charts, PDF and Excel reports | Done |
| 12 | Security review, end-to-end tests, free deployment | Next |

## Decisions

- **Look and motion:** navy dashboard with a breathing wireframe, pulsing agent dots and a theme
  switch. Motion stops when the system asks for reduced motion. Charts that only decorate are
  labelled; charts showing real results will not scroll or move their values.

- **LLM:** Gemini only, called over REST. A rule-based mode works without a key, and the UI
  says which one read the question.
- **Document search:** passages and their vectors are kept in PostgreSQL and compared with NumPy.
  pgvector or ChromaDB can replace this if documents grow.
- **Live agent updates:** Server-Sent Events. Updates only flow from server to browser,
  so WebSockets are not needed.
- **Demo data:** sales/retail, customer churn and finance, plus any CSV or Excel file.
- **Put off from Phase 3:** dataset versions, comparing datasets and joining them. They matter
  once analysis exists.
- **Added later, when first used:** Redis, MLflow, shadcn/ui. Nothing is installed early. Recharts was added in Phase 5.
- **Phase 6 took in most of Phase 7.** Routing needs real agents to route to, so the
  descriptive and diagnostic agents and the question screen were built together. What is left of
  Phase 7 (KPI cards, deeper investigation) moves to Phases 10 and 11.
- **Live progress** uses Server-Sent Events from `/api/agents/execute/stream`. A run takes well
  under a second on the sample data, so it is mainly visible on large files or with Gemini.
- **No graph checkpoints yet.** Runs are short and never pause, so each finished run is saved to
  the database instead.
- **One analytics endpoint:** `/api/analytics/run` takes a tool name, in place of separate
  descriptive and diagnostic endpoints. The agents will call the same registry.

- **Models are not stored, only their results.** Training is repeatable, and loading a saved
  model file can run code.
- **Put off from Phase 8:** MLflow, tuning model settings, budget optimisation.

## If time runs short

Cut multi-dataset joins first.
Login, upload, data quality, questions and prediction stay.
