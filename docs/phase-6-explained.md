# Phase 6 explained (interview notes)

*Phase 8 added the predictive and prescriptive agents to this graph; see
[phase-8-explained.md](phase-8-explained.md).*

## Short version

You type a question. A LangGraph workflow loads the dataset, checks its quality, plans which
analyses answer the question, runs them through two analyst agents, checks the results and writes
an answer. Every step is recorded and saved.

## The graph

```text
START -> data_engineer -> data_quality -> supervisor -+-> descriptive --+-> review -> END
                                                      +-> diagnostic  --+
                                                      +-----------------> (nothing to run)
```

| Node | Does | Can fail how |
|---|---|---|
| data_engineer | Loads the sheet through DatasetLoader, which checks ownership | Retried once if the database connection drops |
| data_quality | Reads or runs the quality check | The run continues without it |
| supervisor | Plans tasks from the question | Says it did not understand |
| descriptive, diagnostic | Run the planned tools. Both run in parallel when both are needed | One failed tool does not lose the others |
| review | Drops broken results, writes the answer, sets the status | |

## How the question is read

No language model is used. The planner:

1. finds column names in the question ("churn" matches `churned`, "unit price" matches
   `unit_price`, "sales" is read as `revenue`);
2. looks for words that show the intent ("why", "top", "trend", "unusual", "factors");
3. turns both into tool names and parameters from the Phase 5 allowlist;
4. writes down every choice the question did not make, such as which column to measure.

It does **not** guess. If it cannot tell what you mean, it says so. If you name a measure the data
does not have ("profit" in the sales sample), it does not swap in another. If you ask why revenue
fell and it rose, the answer says there was no fall.

## Ideas worth explaining

**Why a graph instead of one function?** The nodes, routes, retries and parallel branches are
declared in one place (`workflows/graph.py`). A new agent is a new node and an edge.

**Is it really multi-agent without an LLM?** The agents have separate jobs, inputs and outputs,
and the supervisor routes between them. Their decisions are rules today, not a model. In Phase 9
Gemini replaces the planner's rules, and it can still only choose from the same allowlist.

**What is in the state?** Plain data: ids, the column list, the plan, results and the trace.
Tables and database connections are passed beside the state (the graph's "context"), so the state
can be saved as JSON.

**How do two parallel agents not overwrite each other?** Each writes its own key. The shared
trace and warnings lists use a reducer, which appends instead of replacing.

**Can another user see my questions?** No. Every read filters by the signed-in user, and the
loader refuses a dataset that is not yours. Deleting a dataset deletes its questions.

**Does anything leave the computer?** No. LangGraph can send traces to the LangSmith service;
this is switched off in code.

## Files

| Path | Job |
|---|---|
| `backend/app/workflows/graph.py`, `state.py` | The graph and its state |
| `backend/app/agents/planner.py` | Reads the question |
| `backend/app/agents/data.py`, `analysts.py`, `supervisor.py` | The nodes |
| `backend/app/agents/answer.py` | Writes the answer from computed results |
| `backend/app/services/executions.py`, `api/agents.py` | Save, read and the endpoints |
| `backend/migrations/versions/0004_*.py` | `analysis_requests` and `agent_executions` tables |
| `frontend/src/pages/AskPage.tsx`, `frontend/src/agents/` | The screen |

## Known limits

- English only, and only the words the rules know. Unusual phrasing may be misread. Check
  "Choices made for you" and the steps.
- "Last quarter" means the last complete quarter in the data, not today's date.
- Each question stands alone. Follow-ups such as "and for the North?" are not understood.
- Factor questions test number columns only, at most four.
- Steps appear when the run finishes, not one by one.
- History is kept until the dataset is deleted.
