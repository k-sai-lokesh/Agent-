"""The research agent: finds passages in the user's own documents."""

import logging
import re

from langgraph.runtime import Runtime

from app.agents import planner
from app.agents.base import Context, step
from app.documents import rank
from app.schemas.agents import TaskResult
from app.schemas.analytics import ResultTable, TableColumn, ToolResult
from app.services import documents
from app.workflows.state import AgentState

SHOWN = 3
EXCERPT = 280
logger = logging.getLogger("agentiq.agents")


def _where(passage: documents.Passage) -> str:
    return passage.document + (f", page {passage.page}" if passage.page else "")


def _excerpt(text: str, question: str) -> str:
    """The part of a long passage to quote: from the sentence closest to the question."""
    if len(text) <= EXCERPT:
        return text
    sentences = re.split(r"(?<=[.!?]) +", text)
    scores = rank.by_words(question, sentences)
    best = max(range(len(sentences)), key=lambda i: scores[i])  # the first one, if none match
    quoted = " ".join(sentences[best:])
    if len(quoted) > EXCERPT:
        quoted = quoted[:EXCERPT].rsplit(" ", 1)[0] + " …"
    return ("… " if best else "") + quoted


def _as_result(found: documents.Found, question: str) -> ToolResult:
    how = (
        "Passages were compared by meaning, using Gemini. These are the closest ones, which "
        "may still not answer the question."
        if found.method == "meaning"
        else "Passages were matched by the words they share with the question."
    )
    return ToolResult(
        tool="search_documents",
        title="Passages from your documents",
        level="research",
        findings=[
            f"From {_where(p)}: “{_excerpt(p.text, question)}”" for p in found.passages[:SHOWN]
        ],
        table=ResultTable(
            columns=[
                TableColumn(label="Document"),
                TableColumn(label="Page", format="integer"),
                TableColumn(label="Passage"),
                TableColumn(label="Score", format="number"),
            ],
            rows=[[p.document, p.page, p.text, p.score] for p in found.passages],
        ),
        notes=[how] + ([found.note] if found.note else []),
        rows_used=len(found.passages),
        rows_total=found.searched,
    )


def _query(state: AgentState) -> str:
    """What to search the documents for."""
    question = state["user_question"]
    if len(state["analytical_plan"]["tasks"]) == 1:  # the whole question is for the documents
        return question
    columns = [planner.Column(c["name"], c["kind"], c["unique"]) for c in state["dataset_schema"]]
    return planner.document_part(question, columns, state["row_count"])


def research(state: AgentState, runtime: Runtime[Context]) -> dict:
    context = runtime.context
    trace: list[dict] = []
    results: list[dict] = []
    shared: list[str] = []  # passages the owner allowed to be sent to Gemini
    withheld = False
    note = None
    position = next(
        i for i, t in enumerate(state["analytical_plan"]["tasks"]) if t["agent"] == "research"
    )
    query = _query(state)
    with step(trace, "research", "Search your documents") as record:
        try:
            found = documents.search(context.db, context.user_id, query, context.llm)
        except Exception:
            context.db.rollback()
            logger.exception("Document search failed")
            record.fail("Your documents could not be searched.")
            note = record.error
        else:
            if not found.documents:
                note = "You have no documents yet. Add them on the Documents page."
                record.skip(note)
            elif not found.passages:
                note = "Nothing in your documents matched the question."
                record.skip(note)
            else:
                result = _as_result(found, query)
                record.summary = (
                    f"Found {len(found.passages)} passage(s) by {found.method} in "
                    f"{found.documents} document(s)."
                )
                results.append(
                    {"position": position, "focus": None}
                    | TaskResult(agent="research", task=result.title, result=result).model_dump(
                        mode="json"
                    )
                )
                shared = [f"{_where(p)}: {p.text}" for p in found.passages if p.allow_ai]
                withheld = len(shared) < len(found.passages)
    return {
        "research_results": results,
        "research_passages": shared,
        "research_withheld": withheld,
        "research_note": note,
        "execution_trace": trace,
    }
