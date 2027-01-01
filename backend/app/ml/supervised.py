"""Train, compare and test models.

The model is chosen by cross-validation on the training rows only. The test rows are used
once, to report how good the choice really is. When the data has dates, the test rows are
the latest ones, so a model is never tested on the past of what it learned from.
"""

import hashlib
import threading
import warnings
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from app.analytics.common import AnalysisError, Data, fmt
from app.ml import features, libs

MAX_ROWS = 10_000
SEED = 0
CHOICES = {
    "auto": "Automatic (compare all)",
    "linear": "Linear or logistic regression",
    "ridge": "Ridge regression",
    "lasso": "Lasso regression",
    "tree": "Decision tree",
    "forest": "Random forest",
    "boosting": "Gradient boosting",
    "xgboost": "XGBoost",
}
# Choosing must beat guessing by at least this much to be worth believing.
MIN_GAIN = 0.02


@dataclass
class Candidate:
    key: str
    name: str
    make: Callable[[], Any]


@dataclass
class Score:
    key: str
    name: str
    cv: float
    test: dict[str, float | None]


@dataclass
class Trained:
    task: str
    target: str
    inputs: features.Features
    scores: list[Score]
    chosen: Score
    baseline: Score
    model: Any  # the chosen pipeline, refitted on every usable row
    runner_up: tuple[str, Any] | None  # the next best, for comparison in what-ifs
    importance: list[tuple[str, float]]
    test_rows: int
    error_band: float | None  # 8 in 10 test predictions were this close
    examples: list[tuple[Any, Any, float | None]]  # actual, predicted, probability
    positive: str | None  # the outcome a probability refers to
    risk: list[tuple[int, float]]  # rows most likely to move to that outcome
    notes: list[str]
    rows_used: int

    @property
    def metric(self) -> str:
        if self.task == "regression":
            return "MAE"
        return "ROC-AUC" if self.positive else "F1"

    @property
    def beats_baseline(self) -> bool:
        base, best = self.baseline.cv, self.chosen.cv
        if self.task == "regression":
            return best < base * (1 - MIN_GAIN)
        return best > base + MIN_GAIN


def _candidates(task: str, spread: float) -> list[Candidate]:
    linear = libs.require("sklearn.linear_model")
    tree = libs.require("sklearn.tree")
    ensemble = libs.require("sklearn.ensemble")
    dummy = libs.require("sklearn.dummy")
    xgboost = libs.optional("xgboost")
    small = {"max_depth": 8, "min_samples_leaf": 5, "random_state": SEED}
    forest = {"n_estimators": 100, "min_samples_leaf": 3, "max_depth": 16, "random_state": SEED}
    boosted = {"max_iter": 150, "learning_rate": 0.05, "random_state": SEED,
               "early_stopping": False}
    boosted_xgb = {"n_estimators": 200, "max_depth": 4, "learning_rate": 0.05,
                   "random_state": SEED, "n_jobs": 1}
    if task == "regression":
        found = [
            Candidate("baseline", "Always the average", lambda: dummy.DummyRegressor()),
            Candidate("linear", "Linear regression", lambda: linear.LinearRegression()),
            Candidate("ridge", "Ridge regression", lambda: linear.Ridge(alpha=1.0)),
            Candidate("lasso", "Lasso regression",
                      lambda: linear.Lasso(alpha=max(spread * 0.001, 1e-9), max_iter=5000)),
            Candidate("tree", "Decision tree", lambda: tree.DecisionTreeRegressor(**small)),
            Candidate("forest", "Random forest",
                      lambda: ensemble.RandomForestRegressor(**forest)),
            Candidate("boosting", "Gradient boosting",
                      lambda: ensemble.HistGradientBoostingRegressor(**boosted)),
        ]
        if xgboost:
            found.append(
                Candidate("xgboost", "XGBoost", lambda: xgboost.XGBRegressor(**boosted_xgb))
            )
    else:
        found = [
            Candidate("baseline", "Always the usual outcome",
                      lambda: dummy.DummyClassifier(strategy="prior")),
            Candidate("linear", "Logistic regression",
                      lambda: linear.LogisticRegression(max_iter=2000)),
            Candidate("tree", "Decision tree", lambda: tree.DecisionTreeClassifier(**small)),
            Candidate("forest", "Random forest",
                      lambda: ensemble.RandomForestClassifier(**forest)),
            Candidate("boosting", "Gradient boosting",
                      lambda: ensemble.HistGradientBoostingClassifier(**boosted)),
        ]
        if xgboost:
            found.append(
                Candidate("xgboost", "XGBoost", lambda: xgboost.XGBClassifier(**boosted_xgb))
            )
    return found


def _pipeline(inputs: features.Features, estimator: Any) -> Any:
    compose = libs.require("sklearn.compose")
    preprocessing = libs.require("sklearn.preprocessing")
    impute = libs.require("sklearn.impute")
    pipeline = libs.require("sklearn.pipeline")
    steps = []
    if inputs.numeric:
        steps.append(("numbers", pipeline.make_pipeline(
            impute.SimpleImputer(strategy="median"), preprocessing.StandardScaler()
        ), inputs.numeric))
    if inputs.categorical:
        steps.append(("categories", preprocessing.OneHotEncoder(
            handle_unknown="infrequent_if_exist", max_categories=20, sparse_output=False
        ), inputs.categorical))
    return pipeline.make_pipeline(compose.ColumnTransformer(steps), estimator)


def _fit(inputs: features.Features, candidate: Candidate, x: pd.DataFrame, y: np.ndarray) -> Any:
    model = _pipeline(inputs, candidate.make())
    model.fit(x, y)
    return model


def _metrics(task: str, binary: bool, y: np.ndarray, model: Any, x: pd.DataFrame) -> dict:
    metrics = libs.require("sklearn.metrics")
    predicted = model.predict(x)
    if task == "regression":
        return {
            "mae": float(metrics.mean_absolute_error(y, predicted)),
            "rmse": float(np.sqrt(metrics.mean_squared_error(y, predicted))),
            "r2": float(metrics.r2_score(y, predicted)) if len(np.unique(y)) > 1 else None,
        }
    average = "binary" if binary else "macro"
    scores = {
        "accuracy": float(metrics.accuracy_score(y, predicted)),
        "precision": float(metrics.precision_score(y, predicted, average=average, zero_division=0)),
        "recall": float(metrics.recall_score(y, predicted, average=average, zero_division=0)),
        "f1": float(metrics.f1_score(y, predicted, average=average, zero_division=0)),
        "roc_auc": None,
    }
    if binary and len(np.unique(y)) == 2:
        scores["roc_auc"] = float(metrics.roc_auc_score(y, model.predict_proba(x)[:, 1]))
    return scores


def _train(data: Data, target: str, chosen: list[str] | None, algorithm: str) -> Trained:
    selection = libs.require("sklearn.model_selection")
    inspection = libs.require("sklearn.inspection")
    if algorithm not in CHOICES:
        raise AnalysisError("Unknown model.")
    task, inputs = features.build(data, target, chosen)
    notes: list[str] = []
    x, y_raw, order = inputs.table, inputs.target, inputs.order

    repeated = data.frame.loc[x.index].duplicated()
    if repeated.any():
        x, y_raw = x[~repeated], y_raw[~repeated]
        order = order[~repeated] if order is not None else None
        notes.append(
            f"{int(repeated.sum()):,} repeated row(s) were left out, so the same row is never "
            "in both training and testing. Your file is unchanged."
        )
    if len(x) > MAX_ROWS:
        keep = np.sort(np.random.default_rng(SEED).choice(len(x), MAX_ROWS, replace=False))
        x, y_raw = x.iloc[keep], y_raw.iloc[keep]
        order = order.iloc[keep] if order is not None else None
        notes.append(f"A random {MAX_ROWS:,} rows were used to keep training quick.")
    if order is not None:
        sequence = order.reset_index(drop=True).sort_values(kind="stable").index
        x, y_raw, order = x.iloc[sequence], y_raw.iloc[sequence], order.iloc[sequence]
    features.check_enough(target, task, y_raw)

    positive, labels = None, None
    if task == "regression":
        y = y_raw.to_numpy(dtype="float64")
    else:
        counts = y_raw.value_counts()
        if len(counts) == 2:
            # The rarer outcome is the one worth finding; "Yes" wins a tie.
            names = sorted(counts.index, key=lambda v: (counts[v], v != "Yes"))
            positive = str(names[0])
            labels = [str(names[1]), positive]
        else:
            labels = sorted(str(v) for v in counts.index)
        y = np.array([labels.index(str(v)) for v in y_raw])
    binary = positive is not None

    test_size = max(int(len(x) * 0.2), 10)
    if order is not None:
        train_at = np.arange(len(x) - test_size)
        test_at = np.arange(len(x) - test_size, len(x))
        folds = selection.TimeSeriesSplit(n_splits=4)
        notes.append(
            f"Rows were ordered by '{inputs.order_column}': the model learned from the earlier "
            f"{len(train_at):,} and was tested on the latest {test_size:,}."
        )
    else:
        train_at, test_at = selection.train_test_split(
            np.arange(len(x)), test_size=test_size, random_state=SEED,
            stratify=y if task == "classification" else None,
        )
        splitter = selection.KFold if task == "regression" else selection.StratifiedKFold
        folds = splitter(n_splits=5, shuffle=True, random_state=SEED)
        notes.append(
            f"The model learned from {len(train_at):,} random rows and was tested on the other "
            f"{test_size:,}."
        )
    x_train, y_train = x.iloc[train_at], y[train_at]
    x_test, y_test = x.iloc[test_at], y[test_at]
    if task == "classification" and len(np.unique(y_train)) < len(labels):
        raise AnalysisError("The earlier rows do not contain every outcome, so nothing can be learned.")

    candidates = _candidates(task, float(np.std(y_train)) if task == "regression" else 0.0)
    if algorithm != "auto":
        if algorithm not in {c.key for c in candidates}:
            raise AnalysisError(f"{CHOICES[algorithm]} is not available for this prediction.")
        candidates = [c for c in candidates if c.key in ("baseline", algorithm)]
    elif not any(c.key == "xgboost" for c in candidates):
        notes.append("XGBoost is not installed here, so it was not compared.")

    splits = list(folds.split(x_train, y_train))
    scores: list[Score] = []
    errors: dict[str, np.ndarray] = {}
    for candidate in candidates:
        values, missed = [], []
        for fit_at, check_at in splits:
            if task == "classification" and len(np.unique(y_train[fit_at])) < len(labels):
                continue
            model = _fit(inputs, candidate, x_train.iloc[fit_at], y_train[fit_at])
            x_check, y_check = x_train.iloc[check_at], y_train[check_at]
            found = _metrics(task, binary, y_check, model, x_check)
            if task == "regression":
                values.append(found["mae"])
                missed.append(np.abs(model.predict(x_check) - y_check))
            elif binary:
                if found["roc_auc"] is not None:
                    values.append(found["roc_auc"])
            else:
                values.append(found["f1"])
        if not values:
            raise AnalysisError("There is too little data to compare models fairly.")
        fitted = _fit(inputs, candidate, x_train, y_train)
        scores.append(Score(candidate.key, candidate.name, float(np.mean(values)),
                            _metrics(task, binary, y_test, fitted, x_test)))
        if missed:
            errors[candidate.key] = np.concatenate(missed)

    lower = task == "regression"
    ranked = sorted((s for s in scores if s.key != "baseline"),
                    key=lambda s: s.cv if lower else -s.cv)
    best = ranked[0]
    baseline = next(s for s in scores if s.key == "baseline")
    by_key = {c.key: c for c in candidates}

    tested = _fit(inputs, by_key[best.key], x_train, y_train)
    scoring = "neg_mean_absolute_error" if lower else ("roc_auc" if binary else "f1_macro")
    shuffled = inspection.permutation_importance(
        tested, x_test, y_test, scoring=scoring, n_repeats=5, random_state=SEED,
    )
    weight: dict[str, float] = {}
    for column, value in zip(x.columns, shuffled.importances_mean):
        source = inputs.date_parts.get(column, column)
        weight[source] = weight.get(source, 0.0) + max(float(value), 0.0)
    total = sum(weight.values())
    importance = sorted(
        ((name, value / total) for name, value in weight.items() if total and value > 0),
        key=lambda item: -item[1],
    )

    predicted = tested.predict(x_test)
    chances = tested.predict_proba(x_test)[:, 1] if binary else None
    examples = []
    for i in range(min(10, len(x_test))):
        at = len(x_test) - 1 - i
        if task == "regression":
            examples.append((float(y_test[at]), float(predicted[at]), None))
        else:
            chance = float(chances[at]) if chances is not None else None
            examples.append((labels[y_test[at]], labels[int(predicted[at])], chance))

    model = _fit(inputs, by_key[best.key], x, y)
    second = ranked[1] if len(ranked) > 1 else None
    runner_up = (second.name, _fit(inputs, by_key[second.key], x, y)) if second else None

    # Rows not yet in the outcome, scored by a model that never saw them.
    risk: list[tuple[int, float]] = []
    if binary:
        parts = selection.StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
        chance = np.zeros(len(x))
        for fit_at, check_at in parts.split(x, y):
            part = _fit(inputs, by_key[best.key], x.iloc[fit_at], y[fit_at])
            chance[check_at] = part.predict_proba(x.iloc[check_at])[:, 1]
        waiting = [(int(x.index[i]), float(chance[i])) for i in np.flatnonzero(y == 0)]
        risk = sorted(waiting, key=lambda item: -item[1])[:10]

    band = float(np.quantile(errors[best.key], 0.8)) if lower else None
    notes.append(
        "Every input is assumed to be known before the value being predicted. Remove any that "
        "is only known afterwards."
    )
    if inputs.excluded:
        notes.append("Not used: " + "; ".join(inputs.excluded) + ".")
    quality = best.test.get("r2") if lower else best.test.get("roc_auc")
    if quality is not None and quality > 0.98:
        notes.append(
            "The test result is suspiciously good. The target may be calculated from the "
            "inputs, or an input may give the answer away."
        )

    return Trained(
        task=task, target=target, inputs=inputs, scores=scores, chosen=best, baseline=baseline,
        model=model, runner_up=runner_up, importance=importance, test_rows=test_size,
        error_band=band, examples=examples, positive=positive, risk=risk, notes=notes,
        rows_used=len(x),
    )


# Training takes seconds and gives the same answer for the same data, so the last few
# models are kept in memory. Models are never written to disk or unpickled.
_CACHE_SIZE = 6
_cache: OrderedDict[str, Trained] = OrderedDict()
# One training at a time: it bounds memory and CPU, and two agents never train the same model.
_lock = threading.Lock()


def _key(data: Data, target: str, chosen: list[str] | None, algorithm: str) -> str:
    digest = hashlib.sha256()
    digest.update(pd.util.hash_pandas_object(data.frame, index=True).to_numpy().tobytes())
    digest.update(repr((list(data.kinds.items()), target, chosen, algorithm)).encode())
    return digest.hexdigest()


def train(
    data: Data, target: str, chosen: list[str] | None = None, algorithm: str = "auto"
) -> Trained:
    key = _key(data, target, chosen, algorithm)
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                trained = _train(data, target, chosen, algorithm)
        except AnalysisError:
            raise
        except (ValueError, MemoryError) as error:
            libs.logger.exception("Training failed")
            raise AnalysisError("A model could not be trained on this data.") from error
        _cache[key] = trained
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
        return trained


def describe_score(trained: Trained) -> str:
    """One plain sentence about how good the chosen model is."""
    test = trained.chosen.test
    if trained.task == "regression":
        r2 = f", R² {test['r2']:.2f}" if test["r2"] is not None else ""
        return (
            f"On {trained.test_rows:,} rows it had not seen, it was off by {fmt(test['mae'])} on "
            f"average (guessing the average: {fmt(trained.baseline.test['mae'])}){r2}."
        )
    auc = f", ROC-AUC {test['roc_auc']:.2f}" if test["roc_auc"] is not None else ""
    return (
        f"On {trained.test_rows:,} rows it had not seen, it was right {test['accuracy']:.0%} of "
        f"the time (always guessing the usual outcome: {trained.baseline.test['accuracy']:.0%})"
        f"{auc}."
    )
