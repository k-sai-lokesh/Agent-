"""What-if: change some inputs and see what trained models predict then.

This is a statement about the model, not about the world. A model learned which values go
together; it did not learn what happens when someone deliberately changes one of them.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.analytics.common import AnalysisError, Data
from app.ml import features, formula, supervised

TREE_MODELS = ("Decision tree", "Random forest", "Gradient boosting", "XGBoost")


@dataclass
class Outcome:
    model: str
    before: float  # average predicted value, or predicted share of the positive outcome
    after: float
    total_before: float
    total_after: float


@dataclass
class Scenario:
    trained: supervised.Trained
    changes: list[tuple[str, float]]
    outcomes: list[Outcome]
    notes: list[str]
    formula: str | None = None  # set when the answer is arithmetic, not a model's guess


def _predict(trained: supervised.Trained, model: Any, table: pd.DataFrame) -> np.ndarray:
    if trained.task == "regression":
        return model.predict(table)
    return model.predict_proba(table)[:, 1]


def what_if(data: Data, target: str, changes: list[tuple[str, float]]) -> Scenario:
    task = features.target_task(data, target)
    if task == "classification" and data.frame[target].nunique() != 2:
        raise AnalysisError("A what-if needs a number column or a yes/no outcome to predict.")
    trained = supervised.train(data, target)
    known = formula.find(data, target)
    if known and all(column in known.columns for column, _ in changes):
        return _by_formula(data, target, trained, known, changes)
    table = trained.inputs.table
    changed = table.copy()
    notes = []
    for column, percent in changes:
        if column not in trained.inputs.numeric or column in trained.inputs.date_parts:
            why = next((e for e in trained.inputs.excluded if e.startswith(f"{column}:")), None)
            detail = f" ({why.split(': ', 1)[1]})" if why else ""
            raise AnalysisError(
                f"The model for '{target}' does not use '{column[:50]}' as a number input{detail}."
            )
        changed[column] = table[column] * (1 + percent / 100)
        outside = ((changed[column] > table[column].max()) | (changed[column] < table[column].min()))
        if outside.mean() > 0.02:
            notes.append(
                f"{outside.mean():.0%} of rows end up with a '{column}' outside anything in the "
                "data, where the models have nothing to go on."
            )

    models = [(trained.chosen.name, trained.model)]
    if trained.runner_up:
        models.append(trained.runner_up)
    outcomes = []
    for name, model in models:
        before = _predict(trained, model, table)
        after = _predict(trained, model, changed)
        outcomes.append(Outcome(name, float(before.mean()), float(after.mean()),
                                float(before.sum()), float(after.sum())))
    notes.append("Every other column is held as it is. How people would react is not modelled.")
    notes.append("The models learned what goes together, not what causes what. Test on a small scale.")
    if any(o.model in TREE_MODELS for o in outcomes):
        notes.append("Tree-based models cannot go beyond values they have seen, so they can "
                     "understate the effect of an increase.")
    return Scenario(trained, changes, outcomes, notes)


def _by_formula(
    data: Data,
    target: str,
    trained: supervised.Trained,
    known: formula.Formula,
    changes: list[tuple[str, float]],
) -> Scenario:
    rows = data.frame.loc[trained.inputs.table.index]
    changed = rows.copy()
    for column, percent in changes:
        changed[column] = data.numbers(column).loc[rows.index] * (1 + percent / 100)
    before = data.numbers(target).loc[rows.index]
    # Adjust the recorded values by the difference, so rounding in the file is preserved.
    after = before + (known.compute(changed) - known.compute(rows)).fillna(0.0)
    outcome = Outcome("Arithmetic", float(before.mean()), float(after.mean()),
                      float(before.sum()), float(after.sum()))
    others = [c for c in known.columns if c not in {column for column, _ in changes}]
    notes = []
    if others:
        notes.append(
            f"Held as recorded: {', '.join(others)}. If your change would also move one of "
            "these, add it as the second change."
        )
    return Scenario(trained, changes, [outcome], notes, formula=known.text)
