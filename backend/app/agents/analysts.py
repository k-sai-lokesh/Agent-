"""The four analysis agents. Each runs the tools planned for it."""

import logging

from langgraph.runtime import Runtime

from app.agents.base import Context, step
from app.analytics import registry
from app.analytics.common import AnalysisError
from app.schemas.agents import Task, TaskResult
from app.workflows.state import AgentState

logger = logging.getLogger("agentiq.agents")


def _run_tasks(agent: str, state: AgentState, context: Context) -> tuple[list[dict], list[dict]]:
    assert context.data is not None  # the data engineer always runs first
    trace: list[dict] = []
    results: list[dict] = []
    for position, raw in enumerate(state["analytical_plan"]["tasks"]):
        task = Task.model_validate(raw)
        if task.agent != agent:
            continue
        with step(trace, task.agent, task.title) as record:
            try:
                result = registry.run(task.tool, context.data, task.params)
            except AnalysisError as error:
                record.fail(str(error))
            except Exception:
                # One broken tool must not lose the other results.
                logger.exception("Tool %s failed", task.tool)
                record.fail("Something went wrong inside this analysis.")
            else:
                record.summary = result.findings[0] if result.findings else result.title
                results.append(
                    {"position": position, "focus": task.focus}
                    | TaskResult(agent=task.agent, task=task.title, result=result).model_dump(
                        mode="json"
                    )
                )
    return results, trace


def descriptive(state: AgentState, runtime: Runtime[Context]) -> dict:
    results, trace = _run_tasks("descriptive", state, runtime.context)
    return {"descriptive_results": results, "execution_trace": trace}


def diagnostic(state: AgentState, runtime: Runtime[Context]) -> dict:
    results, trace = _run_tasks("diagnostic", state, runtime.context)
    return {"diagnostic_results": results, "execution_trace": trace}


def predictive(state: AgentState, runtime: Runtime[Context]) -> dict:
    results, trace = _run_tasks("predictive", state, runtime.context)
    return {"predictive_results": results, "execution_trace": trace}


def prescriptive(state: AgentState, runtime: Runtime[Context]) -> dict:
    results, trace = _run_tasks("prescriptive", state, runtime.context)
    return {"prescriptive_results": results, "execution_trace": trace}
