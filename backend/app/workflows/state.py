"""The state that flows through the graph. Plain data only: no tables, no connections."""

import operator
from typing import Annotated, TypedDict


class AgentState(TypedDict, total=False):
    # the request
    execution_id: str
    user_id: str
    dataset_id: str
    sheet: int
    user_question: str
    execution_mode: str
    # what the data engineer found
    dataset_schema: list[dict]
    row_count: int
    column_count: int
    dataset_name: str
    sheet_name: str
    # agent outputs. Each analyst writes its own key, so they can run side by side.
    data_quality_results: dict
    analytical_plan: dict
    selected_agents: list[str]
    descriptive_results: list[dict]
    diagnostic_results: list[dict]
    predictive_results: list[dict]
    prescriptive_results: list[dict]
    research_results: list[dict]
    research_passages: list[str]  # only from documents the owner allowed to be sent
    research_withheld: bool
    research_note: str | None
    # the outcome
    results: list[dict]
    answer: list[str]
    narrative: str | None
    suggestions: list[str]
    workflow_status: str
    # only when a report was asked for
    visualization_results: dict
    report_content: dict
    # appended to by several agents
    execution_trace: Annotated[list[dict], operator.add]
    warnings: Annotated[list[str], operator.add]
