# Phase 10: dashboard, agent monitor, live progress and settings

## What was added

| Screen | What it shows | Where the numbers come from |
|---|---|---|
| Dashboard | Totals, data quality, questions per day, recent activity | `GET /api/dashboard`, counted from your own rows |
| Agents | Each agent's job, what it has done, failures and average time | `GET /api/agents/status`, from the saved agent steps |
| Ask | Agents appear one by one while a question runs | `POST /api/agents/execute/stream` |
| Settings | Name, password, signed-in devices, theme, Gemini, delete account | `/api/auth/...` |

## How the files connect

- `services/dashboard.py` and `services/monitor.py` only read. Every query filters by the owner.
- `services/live.py` runs the graph on its own thread and hands each event to the response.
- `workflows/graph.py` uses LangGraph's `stream` to learn when a node starts and what it recorded.
- `frontend/src/services/stream.ts` reads the events. `agents/LiveRun.tsx` draws them.

## Interview questions

**Why Server-Sent Events and not WebSockets?**
Updates only travel from server to browser. SSE is ordinary HTTP, so the session cookie, the
Origin check and the proxy work unchanged.

**Why not the browser's `EventSource`?**
It can only send GET. A question is sent with POST, so the frontend reads the response body with
`fetch` and splits it into events.

**Why does the run have its own thread?**
The run owns one database session and LangGraph's settings from start to finish. If the browser
closes the page, the run still finishes and appears in the history.

**Is the live progress real?**
Yes. `working` is sent when LangGraph starts a node, and `step` carries the same record that is
saved. A test checks that the two match. Agents with nothing to do are not announced. On small
files a run takes well under a second, so the steps appear almost at once.

**What happens to errors during a stream?**
The status code has already been sent, so the error is an event. Internal error text stays in the
server log. Ownership is checked before the stream starts, so a wrong dataset still gets a 404.

**Why ask for the password again to change it or delete the account?**
Someone at an unlocked computer has the session but not the password. Wrong guesses are limited.
Changing the password signs out every other device.

**What does deleting an account remove?**
The user row, and through database cascades the sessions, datasets, documents, questions and
models, and then the uploaded files. Audit log lines stay, with the user removed from them.

**What is `row_number() over (partition by agent ...)` for?**
It numbers each agent's steps from newest to oldest, so one query returns the latest three of
every agent.

## Limits

- "Current status" of an agent is shown only on the Ask page while your question runs. The Agents
  page shows what is saved.
- Training done on the Predict page does not go through the agents, so it is not in their counts.
- Recent reports will appear on the dashboard when reports exist (Phase 11).
- The rate limiter and live runs assume one server process.
