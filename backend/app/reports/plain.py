"""CSV: every table in the report, one after another."""

import csv
import io

from app.schemas.reports import ReportContent

# A spreadsheet treats text starting with one of these as a formula.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def safe(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    return "" if value is None else value


def as_csv(content: ReportContent) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    row = lambda *cells: writer.writerow([safe(c) for c in cells])

    row(content.title)
    row("Dataset", content.dataset_name)
    row("Question", content.question)
    for heading, lines in (
        ("Summary", content.summary),
        ("Recommendations", content.recommendations),
        ("Limitations", content.limitations),
    ):
        if lines:
            row()
            row(heading)
            for line in lines:
                row(line)
    for block in content.blocks:
        tables = [(block.title, block.table)]
        tables += [(part.title, part.table) for part in block.parts if part.table]
        for title, table in tables:
            row()
            row(title)
            row(*(column.label for column in table.columns))
            for cells in table.rows:
                row(*cells)
    # The mark at the start tells Excel on Windows that the text is UTF-8.
    return out.getvalue().encode("utf-8-sig")
