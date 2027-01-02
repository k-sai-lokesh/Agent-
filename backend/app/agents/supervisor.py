"""The supervisor: plans which agents to run, then checks what they produced."""

from langgraph.graph import END
from langgraph.runtime import Runtime

from app.agents import answer, planner
from app.agents.base import Context, step
from app.agents.planner import Column
from app.llm import planning, summary
from app.llm.gemini import GeminiError
from app.schemas.agents import Plan
from app.schemas.analytics import ToolResult
from app.workflows.state import AgentState

# These can run side by side. The prescriptive agent follows them, so that it can reuse a
# model the predictive agent has just trained.
FIRST = ("descriptive", "diagnostic", "predictive", "research")
ANALYSTS = (*FIRST, "prescriptive")


def _columns(state: AgentState) -> list[Column]:
    return [
        Column(c["name"], c["kind"], c["unique"], c.get("quarters"))
        for c in state["dataset_schema"]
    ]


def plan_work(state: AgentState, runtime: Runtime[Context]) -> dict:
    trace: list[dict] = []
    warnings: list[str] = []
    columns = _columns(state)
    question, rows = state["user_question"], state["row_count"]
    llm = runtime.context.llm
    mode = "rules"
    with step(trace, "supervisor", "Read the question and plan the work") as record:
        plan = None
        found_nothing = False
        wants_report = planner.wants_report(question, columns, rows)
        if planner.only_report(question, columns, rows):
            plan = planner.full_report(columns, rows)
        elif llm:
            try:
                plan = planning.plan(llm, question, columns, rows)
            except GeminiError as error:
                warnings.append(
                    f"Gemini could not be used ({error}), so the built-in rules read this question."
                )
            else:
                found_nothing = plan is None
        if plan is not None:
            if llm and not planner.only_report(question, columns, rows):
                mode = "gemini"
        else:
            plan = planner.plan(question, columns, rows)
            if found_nothing and plan.tasks:
                plan.assumptions.append(
                    "Gemini found no analysis that fits, so the built-in rules read the question."
                )
        if wants_report:
            if not plan.tasks:
                plan = planner.full_report(columns, rows)
            plan.report = True
        selected = [a for a in ANALYSTS if any(t.agent == a for t in plan.tasks)]
        if selected:
            chose = "Gemini chose" if mode == "gemini" else "Chose"
            record.summary = f"{chose} {len(plan.tasks)} analysis step(s) for: {', '.join(selected)}."
        else:
            record.summary = "No analysis matched the question."
    return {
        "analytical_plan": plan.model_dump(mode="json"),
        "execution_mode": mode,
        "selected_agents": selected,
        "suggestions": planner.suggestions(columns, rows),
        "warnings": warnings,
        "execution_trace": trace,
    }


def route(state: AgentState) -> list[str]:
    """Which nodes run next. The first three analysts run in parallel."""
    selected = state["selected_agents"]
    return [a for a in selected if a in FIRST] or selected or ["review"]


def after_review(state: AgentState) -> str:
    """A report is written only when asked for, and only if there is something to put in it."""
    return "visualization" if state["analytical_plan"]["report"] and state["results"] else END


def _sound(item: dict) -> bool:
    """A result must have something to say, and a chart that lines up with its labels."""
    result = ToolResult.model_validate(item["result"])
    if not result.findings or result.rows_used <= 0:
        return False
    chart = result.chart
    return not chart or all(len(s.values) == len(chart.labels) for s in chart.series)


def _summarise(
    state: AgentState, context: Context, results: list[dict], trace: list[dict],
    warnings: list[str],
) -> str | None:
    """Gemini's summary of the computed results, if it was used to read the question."""
    if state["execution_mode"] != "gemini" or not context.llm or not results:
        return None
    # Document excerpts go separately, and only those the owner allowed.
    computed = [r for r in results if r["result"]["tool"] != "search_documents"]
    lines = answer.compose(state["user_question"], computed)
    passages = state.get("research_passages", [])
    if state.get("research_withheld"):
        warnings.append("Passages from documents you did not share were not sent to Gemini.")
    if not lines and not passages:
        return None
    text = None
    with step(trace, "supervisor", "Write a summary with Gemini") as record:
        try:
            text = summary.write(context.llm, state["user_question"], lines, passages)
        except GeminiError as error:
            record.fail(f"No summary: {error}.")
            warnings.append(f"Gemini's summary was not used: {error}.")
        else:
            record.summary = "Every figure in the summary was found in the results."
    return text


def review(state: AgentState, runtime: Runtime[Context]) -> dict:
    """Check the results, put them in planned order and write the answer."""
    trace: list[dict] = []
    warnings: list[str] = []
    plan = Plan.model_validate(state["analytical_plan"])
    note = state.get("research_note")
    with step(trace, "supervisor", "Check the results and write the answer") as record:
        produced = [r for a in ANALYSTS for r in state.get(f"{a}_results", [])]
        results = sorted((r for r in produced if _sound(r)), key=lambda r: r["position"])
        if len(results) < len(produced):
            warnings.append("A result that failed its checks was left out.")

        lines = answer.compose(state["user_question"], results)
        if results:
            status = "completed" if len(results) == len(plan.tasks) else "partial"
            # The answer itself must say which part of the question was not answered.
            lines += [note] if note else []
        elif plan.tasks and note and all(t.agent == "research" for t in plan.tasks):
            status = "not_available"
            lines = [note]
        elif plan.tasks:
            status = "failed"
            lines = ["None of the planned analyses could be run. The steps below say why."]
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
    narrative = _summarise(state, runtime.context, results, trace, warnings)
    return {
        "results": results,
        "answer": lines,
        "narrative": narrative,
        "workflow_status": status,
        "warnings": warnings,
        "execution_trace": trace,
    }
