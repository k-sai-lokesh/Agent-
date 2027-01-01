"""The supervisor: plans which agents to run, then checks what they produced."""

from app.agents import answer, planner
from app.agents.base import step
from app.agents.planner import Column
from app.schemas.agents import Plan
from app.schemas.analytics import ToolResult
from app.workflows.state import AgentState

# These can run side by side. The prescriptive agent follows them, so that it can reuse a
# model the predictive agent has just trained.
FIRST = ("descriptive", "diagnostic", "predictive")
ANALYSTS = (*FIRST, "prescriptive")


def _columns(state: AgentState) -> list[Column]:
    return [
        Column(c["name"], c["kind"], c["unique"], c.get("quarters"))
        for c in state["dataset_schema"]
    ]


def plan_work(state: AgentState) -> dict:
    trace: list[dict] = []
    columns = _columns(state)
    with step(trace, "supervisor", "Read the question and plan the work") as record:
        plan = planner.plan(state["user_question"], columns, state["row_count"])
        selected = [a for a in ANALYSTS if any(t.agent == a for t in plan.tasks)]
        if selected:
            record.summary = (
                f"Chose {len(plan.tasks)} analysis step(s) for: {', '.join(selected)}."
            )
        else:
            record.summary = "No analysis matched the question."
    for missing in plan.unavailable:
        with step(trace, missing.agent, "Requested by the question") as record:
            record.skip(missing.message)
    return {
        "analytical_plan": plan.model_dump(mode="json"),
        "selected_agents": selected,
        "suggestions": planner.suggestions(columns, state["row_count"]),
        "execution_trace": trace,
    }


def route(state: AgentState) -> list[str]:
    """Which nodes run next. The first three analysts run in parallel."""
    selected = state["selected_agents"]
    return [a for a in selected if a in FIRST] or selected or ["review"]


def _sound(item: dict) -> bool:
    """A result must have something to say, and a chart that lines up with its labels."""
    result = ToolResult.model_validate(item["result"])
    if not result.findings or result.rows_used <= 0:
        return False
    chart = result.chart
    return not chart or all(len(s.values) == len(chart.labels) for s in chart.series)


def review(state: AgentState) -> dict:
    """Check the results, put them in planned order and write the answer."""
    trace: list[dict] = []
    warnings: list[str] = []
    plan = Plan.model_validate(state["analytical_plan"])
    with step(trace, "supervisor", "Check the results and write the answer") as record:
        produced = [r for a in ANALYSTS for r in state.get(f"{a}_results", [])]
        results = sorted((r for r in produced if _sound(r)), key=lambda r: r["position"])
        if len(results) < len(produced):
            warnings.append("A result that failed its checks was left out.")

        lines = answer.compose(state["user_question"], results)
        if results:
            status = "completed"
            if len(results) < len(plan.tasks) or plan.unavailable:
                status = "partial"
            # The answer itself must say which part of the question was not answered.
            lines += [u.message for u in plan.unavailable]
        elif plan.tasks:
            status = "failed"
            lines = ["None of the planned analyses could be run. The steps below say why."]
        elif plan.unavailable:
            status = "not_available"
            lines = [u.message for u in plan.unavailable]
        elif plan.notes:
            status = "failed"
            lines = list(plan.notes)
        else:
            status = "unclear"
            lines = [
                "I could not tell which analysis you meant. Name a column or try one of the "
                "example questions."
            ]
        record.summary = f"{len(results)} of {len(plan.tasks)} planned result(s) passed."
    return {
        "results": results,
        "answer": lines,
        "workflow_status": status,
        "warnings": warnings,
        "execution_trace": trace,
    }
