"""The supervisor's rule-based reading of a question. No language model is involved.

It looks for column names and a small set of English words. When it cannot tell what is
being asked it says so, instead of running something at random.
"""

import re
from dataclasses import dataclass

from app.analytics import registry
from app.schemas.agents import Plan, Task, Unavailable

MAX_TASKS = 6
MAX_FACTORS = 4
MAX_TARGET_GROUPS = 10


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    unique: int
    quarters: int | None = None  # date columns: how many calendar quarters have data


# Words too common to identify a column by themselves ("last" in days_since_last_login).
GENERIC = {
    "last", "since", "per", "day", "week", "month", "quarter", "year", "date", "time", "total",
    "count", "number", "name", "percent", "average", "mean", "first", "next", "data", "type",
    "value", "monthly", "weekly", "daily", "quarterly", "yearly",
}
# Different words for the same measure.
METRICS = [
    {"revenue", "sale", "turnover", "income"},
    {"profit", "earning"},
    {"cost", "expense", "spend"},
    {"unit", "quantity", "demand"},
]
# Adding these up across rows means nothing, so they are averaged.
RATES = {"price", "pct", "percent", "rate", "ratio", "age", "score", "tenure", "days"}
PREFERRED_MEASURES = [
    "revenue", "sale", "amount", "profit", "income", "charge", "total", "value", "unit",
]
PREFERRED_GROUPS = ["category", "region", "product", "plan", "segment", "type", "department"]
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
}
GROUPABLE = ("categorical", "boolean", "text")


def stem(word: str) -> str:
    """Cut common endings, so "churned", "churning" and "churn" match."""
    for ending, replacement in (("ies", "y"), ("ing", ""), ("ed", ""), ("s", "")):
        if word.endswith(ending) and len(word) - len(ending) >= 3 and not word.endswith("ss"):
            return word[: -len(ending)] + replacement
    return word


def words(text: str) -> list[str]:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return re.findall(r"[^\W_]+", spaced.lower())


def is_identifier(column: Column, rows: int) -> bool:
    parts = words(column.name)
    if parts and parts[-1] == "id":
        return True
    return column.kind == "text" and column.unique >= rows > 1


def match_columns(question: list[str], columns: list[Column], rows: int) -> dict[str, list[int]]:
    """Columns named in the question, with the positions of the words that named them."""
    stems = [stem(w) for w in question]
    used: set[int] = set()
    found: dict[str, list[int]] = {}
    by_length = sorted(columns, key=lambda c: -len(words(c.name)))

    # Whole names first, longest first, so "unit price" is not read as the column "units".
    for column in by_length:
        positions: list[int] = []
        for part in (stem(w) for w in words(column.name)):
            at = next(
                (i for i, s in enumerate(stems) if s == part and i not in used | set(positions)),
                None,
            )
            if at is None:
                positions = []
                break
            positions.append(at)
        if positions:
            used.update(positions)
            found[column.name] = positions

    # Then one distinctive word of a name, such as "churn" or "tickets".
    for column in by_length:
        if column.name in found or is_identifier(column, rows):
            continue
        for part in (stem(w) for w in words(column.name)):
            if len(part) < 4 or part in GENERIC:
                continue
            at = next(
                (
                    i
                    for i, s in enumerate(stems)
                    if i not in used and len(s) >= 4 and s not in GENERIC
                    and (s.startswith(part) or part.startswith(s))
                ),
                None,
            )
            if at is not None:
                used.add(at)
                found[column.name] = [at]
                break
    return dict(sorted(found.items(), key=lambda item: min(item[1])))


class _Reading:
    """One question against one schema."""

    def __init__(self, question: str, columns: list[Column], rows: int) -> None:
        self.columns = {c.name: c for c in columns}
        self.rows = rows
        self.words = words(question)
        self.plan = Plan()
        self.assumed: set[str] = set()

        matches = match_columns(self.words, columns, rows)
        self.named = [self.columns[name] for name in matches]
        # Words that named a column are not also read as instructions ("monthly charge").
        # Date columns are the exception: "profit by month" is still a monthly question.
        consumed = {
            i for name, at in matches.items() if self.columns[name].kind != "date" for i in at
        }
        self.text = " ".join("_" if i in consumed else w for i, w in enumerate(self.words))
        self.after_by = {
            name
            for name, at in matches.items()
            if min(at) > 0 and self.words[min(at) - 1] in ("by", "per", "each", "which", "across")
        }
        self.missing_metric = self._synonyms(matches)

    def says(self, pattern: str) -> bool:
        return re.search(rf"\b(?:{pattern})\b", self.text) is not None

    def note(self, text: str) -> None:
        if text not in self.plan.notes:
            self.plan.notes.append(text)

    def assume(self, key: str, text: str) -> None:
        if key not in self.assumed:
            self.assumed.add(key)
            self.plan.assumptions.append(text)

    def usable(self, *kinds: str) -> list[Column]:
        return [
            c for c in self.columns.values()
            if c.kind in kinds and not is_identifier(c, self.rows)
        ]

    def _synonyms(self, matches: dict[str, list[int]]) -> str | None:
        """Read "sales" as a revenue column; report a measure the data does not have."""
        matched_positions = {i for at in matches.values() for i in at}
        for i, word in enumerate(self.words):
            if i in matched_positions:
                continue
            for group in METRICS:
                if stem(word) not in group:
                    continue
                column = next(
                    (c for c in self.usable("numeric") if group & {stem(w) for w in words(c.name)}),
                    None,
                )
                if not column:
                    return word
                if column not in self.named:
                    self.named.append(column)
                    self.assume("synonym", f"I read '{word}' as the column '{column.name}'.")
        return None

    # --- choosing columns -------------------------------------------------------------

    def named_measure(self) -> Column | None:
        group = self.named_group()
        return next((c for c in self.named if c.kind == "numeric" and c.name != group), None)

    def measure(self) -> str | None:
        """The number column the question is about, or a stated default."""
        named = self.named_measure()
        if named:
            return named.name
        if self.missing_metric:
            self.note(f"This dataset has no column for '{self.missing_metric}'.")
            return None
        numeric = self.usable("numeric")
        if not numeric:
            self.note("This dataset has no number column to measure.")
            return None
        chosen = next(
            (
                c
                for wanted in PREFERRED_MEASURES
                for c in numeric
                if wanted in (stem(w) for w in words(c.name))
            ),
            numeric[0],
        )
        self.assume("measure", f"You did not name a number column, so I used '{chosen.name}'.")
        return chosen.name

    def named_group(self) -> str | None:
        """A named category. A number column only groups when no category is named."""
        category = next((c.name for c in self.named if c.kind in GROUPABLE), None)
        if category:
            return category
        # "revenue by discount": the column after "by" groups the other one.
        numbers = [c.name for c in self.named if c.kind == "numeric"]
        if len(numbers) > 1 or self.says("how many|count|number of"):
            return next((n for n in numbers if n in self.after_by), None)
        return None

    def main_group(self) -> str | None:
        options = [c for c in self.usable("categorical", "boolean") if 2 <= c.unique <= 50]
        if not options:
            return None
        chosen = next(
            (c for wanted in PREFERRED_GROUPS for c in options if wanted in words(c.name)),
            options[0],
        )
        self.assume("group", f"You did not name a grouping column, so I used '{chosen.name}'.")
        return chosen.name

    def date(self, why_not: str) -> str | None:
        dates = [c for c in self.named if c.kind == "date"] or self.usable("date")
        if not dates:
            self.note(f"This dataset has no date column, so {why_not}.")
            return None
        return dates[0].name

    def period(self) -> str | None:
        for unit, pattern in (
            ("quarter", r"quarters?|quarterly"),
            ("month", r"months?|monthly"),
            ("week", r"weeks?|weekly"),
            ("year", r"years?|yearly|annual|annually"),
            ("day", r"days?|daily"),
        ):
            if self.says(pattern):
                return unit
        return None

    def aggregate(self, measure: str | None) -> str:
        if self.says("how many|count|number of"):
            return "count"
        if self.says("average|mean|avg|typical"):
            return "mean"
        if self.says("median"):
            return "median"
        if measure and RATES & set(words(measure)) and not self.says("total|sum"):
            self.assume("rate", f"Adding up '{measure}' would mean little, so I averaged it.")
            return "mean"
        return "sum"

    def measure_for(self, aggregate_hint: str) -> tuple[str, str | None] | None:
        """(aggregate, measure), or None when a needed measure is not in the data."""
        if aggregate_hint == "count":
            return "count", None
        measure = self.measure()
        if not measure:
            return None
        return self.aggregate(measure), measure

    # --- tasks ------------------------------------------------------------------------

    def add(self, tool: str, params: dict, reason: str, focus: str | None = None) -> None:
        params = {k: v for k, v in params.items() if v is not None}
        if any(t.tool == tool and t.params == params for t in self.plan.tasks):
            return
        spec = registry.TOOLS[tool]
        self.plan.tasks.append(
            Task(
                agent=spec.level, tool=tool, title=spec.title, params=params, reason=reason,
                focus=focus,
            )
        )

    def build(self) -> Plan:
        predict = self.says(
            r"predict\w*|forecast\w*|will|expected|future|likely|next (?:month|quarter|year|week)"
        )
        prescribe = self.says(
            r"recommend\w*|suggest\w*|should|improv\w*|optimi[sz]\w*|"
            r"how (?:can|should) (?:we|i)|how to (?:increase|reduce|grow|decrease)"
        )
        if predict:
            self.plan.unavailable.append(Unavailable(
                agent="predictive",
                message="Prediction and forecasting are not built yet (Phase 8).",
            ))
        if prescribe:
            self.plan.unavailable.append(Unavailable(
                agent="prescriptive",
                message="Recommendations and what-ifs are not built yet (Phase 8).",
            ))

        overview = self.says(r"overview|summar\w*|describ\w*|profile|report|analy[sz]e (?:this|the|my)")
        why = self.says(r"why|reasons?|causes?|caused")
        change = self.says(
            r"decreas\w*|declin\w*|drop\w*|fell|fall\w*|increas\w*|rose|rise\w*|grow\w*|grew|"
            r"chang\w*|(?:go|goes|went|gone) (?:up|down)"
        )
        comparing = self.says(r"compar\w*|versus|vs")
        two_periods = self.says(
            r"(?:last|past|previous) (?:two |2 )?(?:quarters?|months?|years?)|"
            r"(?:quarter|month|year) over (?:quarter|month|year)|period over period"
        ) and not predict
        factors = self.says(
            r"correlat\w*|relat(?:ed|es|ion|ions|ionship|ionships)?|factors?|influenc\w*|"
            r"affect\w*|driv\w*|impact\w*|associat\w*|depend\w*"
        )
        unusual = self.says(r"unusual|anomal\w*|outliers?|strange|suspicious|abnormal|fraud\w*|odd")
        differ = self.says(r"differ\w*|significant\w*")
        trend = self.says(
            r"trends?|over time|history|historical|timeline|daily|weekly|monthly|quarterly|yearly|"
            r"(?:by|per|each|every) (?:day|week|month|quarter|year)"
        )
        distribution = self.says(r"distribut\w*|histogram|frequenc\w*|spread")
        ranking = self.says(
            r"top|bottom|best|worst|highest|lowest|most|least|largest|biggest|smallest|rank\w*"
        )
        which = self.says("which")
        counting = self.says("how many|count|number of")

        target = next(
            (
                c for c in self.named
                if c.kind in ("boolean", "categorical") and 2 <= c.unique <= MAX_TARGET_GROUPS
            ),
            None,
        )
        # "Which factors influence churn?" or "Why do customers churn?"
        explain_target = (
            target is not None and (factors or why) and self.named_measure() is None
        )

        if overview:
            self._overview()

        compare_time = not explain_target and (
            two_periods
            or (comparing and self.period() is not None)
            or (why and (change or self.named_measure() is not None))
            or (change and not (factors or predict or prescribe))
        )
        if compare_time:
            self._compare_time(why)

        if explain_target:
            self._explain(target)
        elif factors and not compare_time:
            focus = self.named_measure()
            self.add(
                "correlation", {}, "You asked what is related.",
                focus=focus.name if focus else None,
            )
            if self.named_group() and focus:
                self._group_test(self.named_group(), focus.name)

        if unusual:
            measure = self.measure()
            if measure:
                self.add("anomalies", {"column": measure}, "You asked for unusual values.")

        group = self.named_group()
        handled = compare_time or explain_target or factors
        if not handled:
            grouped = group is not None and (
                ranking or which or counting or bool(self.after_by) or comparing or differ
            )
            if grouped or (ranking and not self.period() and not unusual):
                self._rank(group)
            if group and (comparing or differ) and self.named_measure():
                self._group_test(group, self.named_measure().name)
            # "Which month had the highest revenue?"
            if (trend or (ranking and self.period())) and not group:
                self._trend()
            elif trend:
                self._trend()

        if distribution:
            named = next((c.name for c in self.named if c.kind != "date"), None)
            column = named or self.measure()
            if column:
                self.add("distribution", {"column": column}, "You asked how values are spread.")

        asks_total = self.says(r"total|sum|average|mean|median|how much|how many|maximum|minimum")
        if not self.plan.tasks and not self.plan.unavailable and asks_total:
            focus = self.named_measure()
            if focus or counting:
                self.add(
                    "summary", {}, "You asked for a figure from a number column.",
                    focus=focus.name if focus else None,
                )
            elif self.missing_metric:
                self.note(f"This dataset has no column for '{self.missing_metric}'.")

        if len(self.plan.tasks) > MAX_TASKS:
            self.plan.tasks = self.plan.tasks[:MAX_TASKS]
            self.note(f"Only the first {MAX_TASKS} analyses were run.")
        if not self.plan.tasks:
            self.plan.assumptions = []  # nothing was run, so nothing was assumed
        return self.plan

    def _overview(self) -> None:
        if self.usable("numeric"):
            self.add("summary", {}, "An overview starts with the number columns.")
        group = self.main_group()
        if group:
            self.add("distribution", {"column": group}, "Shows the mix of the main category.")
        if self.usable("date") and self.usable("numeric"):
            self._trend()

    def _trend(self) -> None:
        date = self.date("a trend over time cannot be shown")
        chosen = self.measure_for("count" if self.says("how many|count|number of") else "")
        if date and chosen:
            self.add(
                "trend",
                {"date": date, "period": self.period() or "month", "aggregate": chosen[0],
                 "measure": chosen[1]},
                "Shows how it moved over time.",
            )

    def _rank(self, group: str | None) -> None:
        group = group or self.main_group()
        chosen = self.measure_for("count" if self.says("how many|count|number of") else "")
        if not group:
            self.note("This dataset has no column to group by.")
        if not group or not chosen or group == chosen[1]:
            return
        limit = re.search(r"\b(?:top|bottom|best|worst) (\d{1,2}|[a-z]+)\b", self.text)
        number = limit.group(1) if limit else ""
        size = int(number) if number.isdigit() else NUMBER_WORDS.get(number, 10)
        lowest = self.says("bottom|worst|lowest|least|smallest")
        self.add(
            "group_by",
            {"group_by": group, "aggregate": chosen[0], "measure": chosen[1],
             "order": "lowest" if lowest else "highest", "limit": min(max(size, 1), 50)},
            f"Compares the groups in '{group}'.",
        )

    def _compare_time(self, why: bool) -> None:
        date = self.date("periods cannot be compared")
        chosen = self.measure_for("count" if self.says("how many|count|number of") else "")
        if not date:
            if why and self.named_measure():
                self.add(
                    "correlation", {}, "Without dates, related columns are the lead to follow.",
                    focus=self.named_measure().name,
                )
            return
        if not chosen:
            return
        aggregate, measure = chosen
        if aggregate == "median":
            self.assume("median", "Periods are compared by total, not median.")
            aggregate = "sum"
        unit = self.period()
        if unit not in ("month", "quarter", "year"):
            if self.columns[date].quarters == 1:
                unit = "month"
                self.assume("period", "The data covers one quarter, so I compared months.")
            else:
                unit = "quarter"
                self.assume("period", "You did not say which periods, so I compared quarters.")
        group = self.named_group() or self.main_group()
        self.add(
            "compare_periods",
            {"date": date, "period": unit, "aggregate": aggregate, "measure": measure,
             "breakdown": group},
            "Finds what changed between the last two periods, and in which groups.",
        )
        if why:
            self.add(
                "trend",
                {"date": date, "period": "month", "aggregate": aggregate, "measure": measure},
                "Shows whether the change is part of a longer movement.",
            )

    def _explain(self, target: Column) -> None:
        numeric = [c.name for c in self.usable("numeric") if c.name != target.name]
        if not numeric:
            self.note("There are no number columns to compare between the groups.")
        for name in numeric[:MAX_FACTORS]:
            self._group_test(target.name, name, f"Tests whether '{name}' differs by '{target.name}'.")
        if len(numeric) > MAX_FACTORS:
            self.note(f"Only the first {MAX_FACTORS} number columns were tested.")
        if len(self.usable("categorical", "boolean")) > 1:
            self.note("Only number columns were tested as factors, not category columns.")

    def _group_test(self, group: str, measure: str, reason: str | None = None) -> None:
        # A test across hundreds of customer IDs or prices would mean nothing.
        if group != measure and 2 <= self.columns[group].unique <= MAX_TARGET_GROUPS:
            self.add(
                "compare_groups", {"group_by": group, "measure": measure},
                reason or "Tests whether the groups really differ.",
            )


def plan(question: str, columns: list[Column], rows: int) -> Plan:
    return _Reading(question, columns, rows).build()


def suggestions(columns: list[Column], rows: int) -> list[str]:
    """Example questions built from the dataset's own columns, so that they work."""
    reading = _Reading("", columns, rows)
    numeric = reading.usable("numeric")
    measure = reading.measure() if numeric else None
    group = reading.main_group()
    examples = ["Give me an overview of this data"]
    if group and measure:
        examples.append(f"Rank {group} by {measure}")
    if measure and reading.usable("date"):
        examples.append(f"Why did {measure} change in the last quarter?")
    flag = next((c.name for c in reading.usable("boolean")), None)
    if flag and numeric:
        examples.append(f"Which factors influence {flag}?")
    elif len(numeric) > 1:
        examples.append(f"What is related to {measure}?")
    if measure:
        examples.append(f"Find unusual values of {measure}")
    return examples
