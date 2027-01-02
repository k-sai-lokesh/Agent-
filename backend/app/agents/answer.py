"""Write the answer from computed results. Every number here was produced by a tool."""

import re

from app.analytics.common import fmt

# "break down by" is not a question about a fall, so "down" alone does not count.
ASKED_DOWN = re.compile(
    r"\b(decreas\w*|declin\w*|drop\w*|fell|fall\w*|(?:go|goes|went|gone) down)\b", re.IGNORECASE
)
ASKED_UP = re.compile(
    r"\b(increas\w*|rose|rise\w*|grow\w*|grew|(?:go|goes|went|gone) up)\b", re.IGNORECASE
)
UNCLEAR = "does not show a clear difference"


def _summary_lines(result: dict, focus: str | None) -> list[str]:
    labels = [c["label"] for c in result["table"]["columns"]]
    row = next((r for r in result["table"]["rows"] if r[0] == focus), None)
    if not row:
        return result["findings"][:1]
    value = dict(zip(labels, row))
    return [
        f"{focus}: total {fmt(value['Sum'])}, average {fmt(value['Mean'])}, median "
        f"{fmt(value['Median'])}, from {fmt(value['Min'])} to {fmt(value['Max'])}."
    ]


def _correlation_lines(result: dict, focus: str | None) -> list[str]:
    pairs = [r for r in result["table"]["rows"] if focus in (r[0], r[1])] if focus else []
    if not pairs:
        return result["findings"][:3]
    return [
        f"{other}: {row[3]} {'positive' if row[2] > 0 else 'negative'} relationship with "
        f"{focus} (r = {row[2]:+.2f})."
        for row in pairs[:3]
        for other in [row[1] if row[0] == focus else row[0]]
    ]


def _ranking_lines(result: dict) -> list[str]:
    rows = result["table"]["rows"]
    lines = result["findings"][:2]
    if len(rows) > 2:
        named = ", ".join(f"{r[0]} ({fmt(r[1])})" for r in rows[:5])
        lines.insert(1, f"In order: {named}.")
    return lines


def _factor_line(result: dict) -> str:
    findings = result["findings"]
    if any(UNCLEAR in f for f in findings):
        return f"{findings[0]} No clear difference."
    return " ".join(findings[:2])


def compose(question: str, results: list[dict]) -> list[str]:
    lines: list[str] = []
    tests = [r for r in results if r["result"]["tool"] == "compare_groups"]
    # The largest differences first. Results without a single effect size keep their order.
    tests.sort(key=lambda r: -abs(r["result"]["effect"] or 0))

    for item in results:
        result, tool, focus = item["result"], item["result"]["tool"], item["focus"]
        if tool == "compare_groups":
            continue
        if tool == "group_by":
            lines += _ranking_lines(result)
        elif tool == "summary":
            lines += _summary_lines(result, focus)
        elif tool == "correlation":
            lines += _correlation_lines(result, focus)
            lines.append("These are associations, not proof of cause.")
        elif tool == "compare_periods":
            down, up = ASKED_DOWN.search(question), ASKED_UP.search(question)
            # Say so when the question assumes a change that did not happen.
            if down and not up and result["direction"] != "down":
                lines.append("You asked about a fall, but there was none between these periods.")
            if up and not down and result["direction"] != "up":
                lines.append("You asked about a rise, but there was none between these periods.")
            lines.append(result["findings"][0])
            lines += [f for f in result["findings"][1:] if f.startswith("The largest move")]
        elif tool == "search_documents":
            lines += result["findings"]
        elif tool in ("predict", "forecast", "what_if", "recommend"):
            lines += result["findings"]
            if tool == "predict":
                lines += [n for n in result["notes"] if n.startswith("In your data")]
            if tool == "recommend" and result["table"]["rows"]:
                lines.append("These come from past patterns, not proof that an action will work.")
        else:
            lines += result["findings"][:2]

    if len(tests) == 1:
        findings = tests[0]["result"]["findings"]
        lines += [findings[0], findings[-1]]
    elif tests:
        lines += [_factor_line(r["result"]) for r in tests]
        lines.append("A difference between groups is not proof of cause.")
    return lines
