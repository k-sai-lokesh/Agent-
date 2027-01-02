"""The LangGraph workflow.

START -> data_engineer -> data_quality -> supervisor
supervisor  -> descriptive, diagnostic, predictive, research (only those planned, side by side)
            -> prescriptive -> review -> END
                            review -> visualization -> report -> END   (when asked for)
(the supervisor goes straight to prescriptive or review when nothing else is needed)
"""

import uuid
from collections.abc import Callable
from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy
from langsmith import tracing_context
from sqlalchemy.exc import OperationalError

from app.agents import analysts, data, reporting, research, supervisor
from app.agents.base import Context
from app.workflows.state import AgentState

# The graph has no loops; this is a backstop in case one is ever added by mistake.
RECURSION_LIMIT = 12


@lru_cache
def build():
    graph = StateGraph(AgentState, context_schema=Context)
    graph.add_node(
        "data_engineer",
        data.data_engineer,
        # Only a dropped database connection is worth trying again.
        retry_policy=RetryPolicy(max_attempts=2, retry_on=OperationalError),
    )
    graph.add_node("data_quality", data.data_quality)
    graph.add_node("supervisor", supervisor.plan_work)
    graph.add_node("descriptive", analysts.descriptive)
    graph.add_node("diagnostic", analysts.diagnostic)
    graph.add_node("predictive", analysts.predictive)
    graph.add_node("research", research.research)
    graph.add_node("prescriptive", analysts.prescriptive)
    graph.add_node("review", supervisor.review)
    graph.add_node("visualization", reporting.visualization)
    graph.add_node("report", reporting.report)

    graph.add_edge(START, "data_engineer")
    graph.add_edge("data_engineer", "data_quality")
    graph.add_edge("data_quality", "supervisor")
    graph.add_conditional_edges("supervisor", supervisor.route, [*supervisor.ANALYSTS, "review"])
    for analyst in supervisor.FIRST:
        graph.add_edge(analyst, "prescriptive")
    graph.add_edge("prescriptive", "review")
    graph.add_conditional_edges("review", supervisor.after_review, ["visualization", END])
    graph.add_edge("visualization", "report")
    graph.add_edge("report", END)
    return graph.compile()


def run(
    context: Context, dataset_id: uuid.UUID, sheet: int, question: str,
    warnings: list[str] | None = None,
    on_event: Callable[[str, dict], None] | None = None,
) -> AgentState:
    state: AgentState = {
        "execution_id": str(uuid.uuid4()),
        "user_id": str(context.user_id),
        "dataset_id": str(dataset_id),
        "sheet": sheet,
        "user_question": question,
        "execution_mode": "rules",
        "execution_trace": [],
        "warnings": warnings or [],
    }
    # LangSmith would send the state, which holds results from your data, to a hosted
    # service if a tracing variable happened to be set. Keep it on this machine.
    with tracing_context(enabled=False):
        config = {"recursion_limit": RECURSION_LIMIT}
        if not on_event:
            return build().invoke(state, config, context=context)
        final = state
        for mode, item in build().stream(
            state, config, context=context, stream_mode=["tasks", "values"]
        ):
            if mode == "values":
                final = item
            else:
                _report(item, on_event)
        return final


def _report(task: dict, on_event: Callable[[str, dict], None]) -> None:
    """Pass on what LangGraph says about one node: that it started, or what it recorded."""
    if "result" in task:
        for recorded in (task["result"] or {}).get("execution_trace", []):
            on_event("step", recorded)
        return
    node = task["name"]
    # The prescriptive node is passed through even with nothing to do. Do not announce that.
    if node in supervisor.ANALYSTS and node not in task["input"]["selected_agents"]:
        return
    on_event("working", {"agent": "supervisor" if node == "review" else node})
