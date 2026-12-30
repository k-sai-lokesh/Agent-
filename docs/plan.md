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
| 6 | LangGraph state, supervisor, routing, execution trace | Next |
| 7 | Descriptive and diagnostic agents, analytics workspace | |
| 8 | Predictive and prescriptive agents, what-if | |
| 9 | Gemini planning, document search (RAG) | |
| 10 | Dashboard, agent monitor, settings | |
| 11 | Charts, PDF and Excel reports | |
| 12 | Security review, end-to-end tests, free deployment | |

## Decisions

- **Look and motion:** navy dashboard with a breathing wireframe, pulsing agent dots and a theme
  switch. Motion stops when the system asks for reduced motion. Charts that only decorate are
  labelled; charts showing real results will not scroll or move their values.

- **LLM:** Gemini first, behind a provider interface. A rule-based mode works without a key,
  and the UI will say which mode ran.
- **Live agent updates:** Server-Sent Events. Updates only flow from server to browser,
  so WebSockets are not needed.
- **Demo data:** sales/retail, customer churn and finance, plus any CSV or Excel file.
- **Put off from Phase 3:** dataset versions, comparing datasets and joining them. They matter
  once analysis exists.
- **Added later, when first used:** Redis, MLflow, shadcn/ui. Nothing is installed early. Recharts was added in Phase 5.
- **One analytics endpoint:** `/api/analytics/run` takes a tool name, in place of separate
  descriptive and diagnostic endpoints. The agents will call the same registry.

## If time runs short

Cut in this order: document search, multi-dataset joins, what-if controls.
Login, upload, data quality, questions and prediction stay.
