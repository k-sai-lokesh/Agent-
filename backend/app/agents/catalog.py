"""All ten agents, including those not built yet, so the screen never implies they exist."""

from app.schemas.agents import AgentInfo, AgentName

_AGENTS: list[tuple[AgentName, str, str, bool, int]] = [
    ("supervisor", "Supervisor", "Reads the question, plans the work and checks the results.",
     True, 6),
    ("data_engineer", "Data engineer", "Loads the dataset and inspects its columns.", True, 6),
    ("data_quality", "Data quality", "Reports missing, repeated and inconsistent values.",
     True, 6),
    ("descriptive", "Descriptive analyst", "Answers what happened.", True, 6),
    ("diagnostic", "Diagnostic analyst", "Looks into why it happened.", True, 6),
    ("predictive", "Predictive analyst", "Forecasts and predicts with tested models.", False, 8),
    ("prescriptive", "Prescriptive analyst", "Recommends actions and runs what-ifs.", False, 8),
    ("research", "Research", "Finds supporting passages in your documents.", False, 9),
    ("visualization", "Visualization", "Chooses and builds charts for a report.", False, 11),
    ("report", "Report writer", "Creates PDF and Excel reports.", False, 11),
]


def agents() -> list[AgentInfo]:
    return [
        AgentInfo(name=name, title=title, description=text, available=available, phase=phase)
        for name, title, text, available, phase in _AGENTS
    ]
