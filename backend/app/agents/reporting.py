"""The visualization and report agents. They run when a report was asked for."""

from langgraph.runtime import Runtime

from app.agents.base import Context, step
from app.reports import build
from app.schemas.agents import Step, TaskResult
from app.schemas.reports import Figure, Kpi
from app.workflows.state import AgentState


def draw(
    results: list[TaskResult], rows: int, quality_score: float | None, trace: list[dict]
) -> dict:
    with step(trace, "visualization", "Choose charts and key figures") as record:
        chosen = build.charts(results, rows, quality_score)
        drawn = sum(bool(f["main"]) + sum(map(bool, f["parts"])) for f in chosen["figures"])
        record.summary = f"Chose {drawn} chart(s) and {len(chosen['kpis'])} key figure(s)."
    return chosen


def write(trace: list[dict], earlier: list[dict], **facts) -> dict:
    """`earlier` are the steps already taken, so the report can say how it was made."""
    with step(trace, "report", "Assemble the report") as record:
        content = build.assemble(
            steps=[Step.model_validate(s) for s in earlier], **facts
        )
        record.summary = (
            f"{len(content.blocks)} section(s) and {len(content.recommendations)} "
            "recommendation(s)."
        )
    return content.model_dump(mode="json")


def visualization(state: AgentState, runtime: Runtime[Context]) -> dict:
    trace: list[dict] = []
    results = [TaskResult.model_validate(r) for r in state["results"]]
    chosen = draw(results, state["row_count"], state["data_quality_results"].get("score"), trace)
    return {
        "visualization_results": {
            "figures": [
                {
                    "main": f["main"] and f["main"].model_dump(mode="json"),
                    "parts": [p and p.model_dump(mode="json") for p in f["parts"]],
                }
                for f in chosen["figures"]
            ],
            "kpis": [k.model_dump(mode="json") for k in chosen["kpis"]],
        },
        "execution_trace": trace,
    }


def report(state: AgentState, runtime: Runtime[Context]) -> dict:
    picture = lambda f: Figure.model_validate(f) if f else None
    drawn = state["visualization_results"]
    trace: list[dict] = []
    content = write(
        trace,
        state["execution_trace"],
        title=f"Report on {state['dataset_name']}",
        question=state["user_question"],
        dataset_name=state["dataset_name"],
        sheet_name=state["sheet_name"],
        rows=state["row_count"],
        columns=state["column_count"],
        quality=state["data_quality_results"],
        planned_by=state["execution_mode"],
        results=[TaskResult.model_validate(r) for r in state["results"]],
        chosen={
            "figures": [
                {"main": picture(f["main"]), "parts": [picture(p) for p in f["parts"]]}
                for f in drawn["figures"]
            ],
            "kpis": [Kpi.model_validate(k) for k in drawn["kpis"]],
        },
        summary=state["answer"],
        narrative=state["narrative"],
        plan=state["analytical_plan"],
        warnings=state["warnings"],
    )
    return {"report_content": content, "execution_trace": trace}
