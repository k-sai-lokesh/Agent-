"""The supervisor's rule-based reading of a question. No language model is involved.

It looks for column names and a small set of English words. When it cannot tell what is
being asked it says so, instead of running something at random.
"""

import re
from dataclasses import dataclass

from app.analytics import registry
from app.ml import forecast as forecasting
from app.schemas.agents import Plan, Task

MAX_TASKS = 6
MAX_REPORT_TASKS = 8
# Words that ask for a report.
REPORT_WORDS = r"reports?|pdf|excel|xlsx|export|download"
# A question made only of these asks for a report and names nothing to put in it.
REPORT_FILLER = frozenset(
    "a an the of on in into to as and or for with this that it my our me us i we you can "
    "could please need want would like give get make create generate build write prepare "
    "produce show export download report reports pdf excel xlsx file format document "
    "complete full whole detailed business analysis analytics analytical overview summary "
    "data dataset now".split()
)
MAX_FACTORS = 4
MAX_TARGET_GROUPS = 10


def research_task() -> Task:
    return Task(
        agent="research", tool="search_documents", title="Search your documents", params={},
        reason="The question asks about something your documents may cover.",
    )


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
    {"profit", "earning", "profitability", "profitable"},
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
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20,
}
# Words that make a percentage a fall.
FALLING = (
    r"decreas\w*|drop\w*|cut\w*|reduc\w*|lower\w*|fall\w*|fell|down|less|shrink\w*|halv\w*|declin\w*"
)
PERCENT = re.compile(r"([-+]?\d+(?:\.\d+)?)\s*(?:%|percent\b|pct\b)|\b(half|halve\w*|doubl\w*)\b")
CLAUSE = re.compile(r"\band\b|\bif\b|\bthen\b|\bwhile\b|[,;?]")
GROUPABLE = ("categorical", "boolean", "text")
# Words that mean a question is about the user's documents.
ABOUT_DOCUMENTS = (
    r"documents?|polic(?:y|ies)|handbook|manual|guidelines?|procedures?|agreement|"
    r"according to|defin(?:e|ed|es|ition)|what (?:does|do) [a-z0-9_ ]+ say"
)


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
        self.question = question.lower()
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

    # --- looking ahead ----------------------------------------------------------------

    def outcome(self) -> Column | None:
        """A named yes/no column, or a named category with a few values."""
        for kinds in (("boolean",), ("categorical",)):
            for c in self.named:
                if c.kind in kinds and c.unique == 2:
                    return c
        return None

    def target(self, what: str, exclude: set[str] = frozenset()) -> str | None:
        """What to predict or improve: a named column, or a stated default."""
        flag = self.outcome()
        if flag and flag.name not in exclude:
            return flag.name
        named = next(
            (c for c in self.named if c.kind == "numeric" and c.name not in exclude), None
        )
        if named:
            return named.name
        if self.missing_metric:
            self.note(f"This dataset has no column for '{self.missing_metric}'.")
            return None
        numeric = [c for c in self.usable("numeric") if c.name not in exclude]
        money = next(
            (
                c for wanted in ("revenue", "sale", "amount", "profit", "income")
                for c in numeric if wanted in (stem(w) for w in words(c.name))
            ),
            None,
        )
        flags = [c for c in self.usable("boolean") if c.name not in exclude]
        chosen = money or (flags[0] if flags else numeric[0] if numeric else None)
        if not chosen:
            self.note("This dataset has no column that could be predicted.")
            return None
        self.assume("target", f"You did not name {what}, so I used '{chosen.name}'.")
        return chosen.name

    def horizon(self) -> tuple[str, int]:
        """(period, how many ahead) from "next three months" and the like."""
        found = re.search(r"\bnext (?:(\d{1,3}|[a-z]+) )??(day|week|month|quarter|year)s?\b", self.text)
        if found:
            word, unit = found.group(1) or "", found.group(2)
            count = int(word) if word.isdigit() else NUMBER_WORDS.get(word)
            if count:
                period, ahead = ("month", 12 * count) if unit == "year" else (unit, count)
            elif word:  # "next few months"
                period, ahead = "month", 3
                self.assume("horizon", "You did not say how far ahead, so I looked 3 months ahead.")
            else:
                period, ahead = {"quarter": ("month", 3), "year": ("month", 12)}.get(unit, (unit, 1))
        else:
            unit = self.period()
            period, ahead = ("month", 12) if unit == "year" else (unit or "month", 3)
            self.assume(
                "horizon", f"You did not say how far ahead, so I looked {ahead} {period}s ahead."
            )
        if ahead > forecasting.MAX_HORIZON:
            ahead = forecasting.MAX_HORIZON
            self.note(f"Only {ahead} {period}s ahead can be forecast.")
        return period, max(ahead, 1)

    def _predict(self) -> None:
        flag = self.outcome()
        from_inputs = self.says("from|using|based on")
        over_time = self.says(r"forecast\w*|future|next(?: \w+)? (?:day|week|month|quarter|year)s?")
        dates = self.usable("date")
        counting = self.says("how many|count|number of")
        if not flag and dates and not from_inputs:
            self._forecast(counting)
            return
        if not flag and over_time and not dates:
            self.date("the future cannot be forecast")
            return
        target = self.target("what to predict")
        if not target:
            return
        inputs = [c.name for c in self.named if c.name != target] if from_inputs else []
        if over_time and flag:
            self.note(f"'{target}' is predicted row by row, not for a particular date.")
        self.add(
            "predict", {"target": target, "features": inputs or None},
            f"Trains and tests models that predict '{target}'.",
        )

    def _forecast(self, counting: bool) -> None:
        date = self.date("the future cannot be forecast")
        chosen = self.measure_for("count" if counting else "")
        if not date or not chosen:
            return
        aggregate, measure = chosen
        if aggregate == "median":
            aggregate = "sum"
            self.assume("median", "Forecasts are of totals, not medians.")
        group = self.named_group()
        if group:
            self.note(f"The forecast covers all rows together; it is not split by '{group}'.")
        period, ahead = self.horizon()
        self.add(
            "forecast",
            {"date": date, "aggregate": aggregate, "measure": measure, "period": period,
             "horizon": ahead},
            "Tests forecasting methods on past data and uses the most accurate.",
        )

    def changes(self) -> list[tuple[str, float]]:
        """("unit_price", 10.0) for each "... price ... 10%" clause."""
        found = []
        numeric = self.usable("numeric")
        for clause in CLAUSE.split(self.question):
            amount = PERCENT.search(clause)
            if not amount:
                continue
            number, word = amount.group(1), amount.group(2)
            value = float(number) if number else (100.0 if word.startswith("doubl") else 50.0)
            falling = re.search(rf"\b(?:{FALLING})\b", clause) is not None
            if falling and not (word or "").startswith("doubl"):
                value = -abs(value)
            said = words(clause)
            names = list(match_columns(said, numeric, self.rows))
            if not names:  # "quantity" for a column called units
                stems = {stem(w) for w in said}
                alike = [
                    c.name for group in METRICS if group & stems for c in numeric
                    if group & {stem(w) for w in words(c.name)}
                ]
                names = sorted(alike, key=lambda n: len(words(n)))[:1]  # "units", not "unit_price"
            if names:
                found.append((names[-1], value))
        return found

    def _what_if(self) -> None:
        changes = list(dict(self.changes()).items())
        if not changes:
            self.note(
                "For a what-if, name a number column and a percentage, such as "
                f"'what if {self._example_column()} rises by 10%?'"
            )
            return
        if len(changes) > 2:
            self.note("Only the first two changes were applied.")
        if any(not -90 <= value <= 500 for _, value in changes):
            self.note("A what-if change must be between -90% and +500%.")
            return
        changed = {name for name, _ in changes[:2]}
        target = self.target("what to watch", exclude=changed)
        if not target:
            return
        params = {"target": target, "column": changes[0][0], "change": changes[0][1]}
        if len(changes) > 1:
            params |= {"column2": changes[1][0], "change2": changes[1][1]}
        self.add("what_if", params, f"Estimates how '{target}' would respond.")

    def _example_column(self) -> str:
        numeric = [c.name for c in self.usable("numeric")]
        return next((n for n in numeric if "price" in n or "charge" in n), numeric[0] if numeric else "price")

    def _recommend(self) -> None:
        target = self.target("what to improve")
        if target:
            self.add(
                "recommend", {"target": target},
                f"Looks for patterns that point to actions on '{target}'.",
            )

    def build(self) -> Plan:
        percent = PERCENT.search(self.question) is not None
        what_if = (
            self.says(r"what if|simulat\w*|scenarios?")
            or (self.says("if") and (percent or self.says("what")))
            or (percent and self.says("should|suppose"))
        )
        predict = self.says(
            r"predict\w*|forecast\w*|expected|future|likely to|"
            r"next(?: \w+)? (?:day|week|month|quarter|year)s?"
        ) or (self.says("will") and not what_if)
        prescribe = self.says(
            r"recommend\w*|suggest\w*|improv\w*|optimi[sz]\w*|"
            r"how (?:can|should|do) (?:we|i)|how to (?:increase|reduce|grow|decrease)"
        ) or (self.says("should") and not what_if)
        ahead = predict or prescribe or what_if

        about_documents = self.says(ABOUT_DOCUMENTS)
        # A question only about documents is not also an analysis of the table.
        if about_documents and not self.named and not self.missing_metric:
            self.plan.tasks.append(research_task())
            return self.plan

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
        ) and not ahead
        factors = self.says(
            r"correlat\w*|relat(?:ed|es|ion|ions|ionship|ionships)?|factors?|influenc\w*|"
            r"affect\w*|driv\w*|impact\w*|associat\w*|depend\w*"
        ) and not what_if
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

        compare_time = not explain_target and not what_if and (
            two_periods
            or (comparing and self.period() is not None)
            or (why and (change or self.named_measure() is not None))
            or (change and not (factors or ahead))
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
        # A question about the future or about actions is not also a request for a ranking,
        # unless it says so.
        asked_ranking = self.says(r"rank\w*|compar\w*|(?:top|bottom) \w+")
        handled = compare_time or explain_target or factors or (ahead and not asked_ranking)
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
        if not self.plan.tasks and not ahead and asks_total:
            focus = self.named_measure()
            if focus or counting:
                self.add(
                    "summary", {}, "You asked for a figure from a number column.",
                    focus=focus.name if focus else None,
                )
            elif self.missing_metric:
                self.note(f"This dataset has no column for '{self.missing_metric}'.")

        if what_if:
            self._what_if()
        elif predict:
            self._predict()
        if prescribe:
            self._recommend()

        if len(self.plan.tasks) > MAX_TASKS:
            self.plan.tasks = self.plan.tasks[:MAX_TASKS]
            self.note(f"Only the first {MAX_TASKS} analyses were run.")
        if about_documents:
            self.plan.tasks.append(research_task())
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


def document_part(question: str, columns: list[Column], rows: int) -> str:
    """The question without its clauses about columns, which would mislead a text search."""
    kept = [
        part.strip()
        for part in CLAUSE.split(question.lower())
        if re.search(rf"\b(?:{ABOUT_DOCUMENTS})\b", part)
        or not match_columns(words(part), columns, rows)
    ]
    return " ".join(p for p in kept if p) or question


def wants_report(question: str, columns: list[Column], rows: int) -> bool:
    # Words that named a column do not count: "downloads" may be something to analyse.
    return _Reading(question, columns, rows).says(REPORT_WORDS)


def only_report(question: str, columns: list[Column], rows: int) -> bool:
    return wants_report(question, columns, rows) and set(words(question)) <= REPORT_FILLER


def full_report(columns: list[Column], rows: int) -> Plan:
    """Everything worth saying about a dataset, as far as its columns allow."""
    reading = _Reading("", columns, rows)
    reading.assume(
        "report",
        "This report covers the dataset as a whole: an overview, trends, rankings, "
        "relationships, unusual values, a forecast and recommendations, where the data allows.",
    )
    numeric = reading.usable("numeric")
    dated = bool(reading.usable("date"))
    measure = reading.measure() if numeric else None
    group = reading.main_group()
    if numeric:
        reading.add("summary", {}, "An overview starts with the number columns.")
    if dated and measure:
        reading._trend()
        reading._compare_time(why=False)
    if group and measure:
        reading._rank(group)
    if len(numeric) > 1:
        reading.add("correlation", {}, "Shows which numbers move together.")
    if measure:
        reading.add("anomalies", {"column": measure}, "Unusual values are worth checking.")
    if dated and measure:
        reading._forecast(counting=False)
    reading._recommend()
    del reading.plan.tasks[MAX_REPORT_TASKS:]
    reading.plan.report = True
    return reading.plan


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
    if measure and reading.usable("date"):
        examples.append(f"Forecast {measure} for the next 3 months")
    elif flag:
        examples.append(f"Predict {flag}")
    if flag:
        examples.append(f"What should we do about {flag}?")
    elif measure:
        examples.append(f"How can we improve {measure}?")
    if measure:
        examples.append(f"Find unusual values of {measure}")
    return examples
