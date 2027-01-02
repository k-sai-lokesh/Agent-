"""An Excel workbook: a summary sheet, then one sheet per analysis with a real Excel chart."""

import io
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.schemas.analytics import ResultTable
from app.schemas.reports import Figure, ReportContent

# "percent" values are already in percent, so the sign is only added to the display.
NUMBER_FORMATS = {
    "number": "#,##0.00",
    "integer": "#,##0",
    "percent": '0.0"%"',
    "p_value": "0.0000",
}
HEADER = PatternFill("solid", fgColor="1F3A8A")
MAX_CELL = 32_000
LONG_TEXT, WIDE = 30, 48


class _Sheet:
    """Writes downwards, one row at a time."""

    def __init__(self, sheet: Worksheet) -> None:
        self.sheet = sheet
        self.row = 1

    def put(self, row: int, column: int, value: object, number_format: str | None = None):
        cell = self.sheet.cell(row=row, column=column)
        if isinstance(value, str):
            cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:MAX_CELL]
            # Text from a file must never run as a formula, whatever it starts with.
            cell.data_type = "s"
        else:
            cell.value = value
            if number_format:
                cell.number_format = number_format
        return cell

    def line(self, *values: object, bold: bool = False, size: int | None = None) -> None:
        for column, value in enumerate(values, start=1):
            cell = self.put(self.row, column, value)
            if bold or size:
                cell.font = Font(bold=bold, size=size or 11)
        self.row += 1

    def paragraph(self, text: str) -> None:
        self.put(self.row, 1, text).alignment = Alignment(wrap_text=True, vertical="top")
        self.sheet.merge_cells(
            start_row=self.row, start_column=1, end_row=self.row, end_column=8
        )
        self.sheet.row_dimensions[self.row].height = 15 * (1 + len(text) // 100)
        self.row += 1

    def gap(self) -> None:
        self.row += 1

    def table(self, table: ResultTable) -> None:
        for column, header in enumerate(table.columns, start=1):
            cell = self.put(self.row, column, header.label)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HEADER
        self.row += 1
        for cells in table.rows:
            for column, (value, header) in enumerate(zip(cells, table.columns), start=1):
                if isinstance(value, str):
                    value = value.removesuffix(" 00:00:00")  # a date with no time of day
                cell = self.put(self.row, column, value, NUMBER_FORMATS.get(header.format))
                if isinstance(value, str) and len(value) > LONG_TEXT:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
                    letter = get_column_letter(column)
                    self.sheet.column_dimensions[letter].width = WIDE
            self.row += 1

    def figure(self, figure: Figure) -> None:
        """The chart's own numbers, then a chart that reads them."""
        self.line(f"Chart data: {figure.title}", bold=True)
        top = self.row
        self.line("", *(s.name for s in figure.series), bold=True)
        for i, label in enumerate(figure.labels):
            self.put(self.row, 1, label)
            for column, series in enumerate(figure.series, start=2):
                self.put(self.row, column, series.values[i], "#,##0.00")
            self.row += 1
        bottom = self.row - 1
        width = len(figure.series) + 1

        if figure.style == "matrix":
            area = f"B{top + 1}:{get_column_letter(width)}{bottom}"
            self.sheet.conditional_formatting.add(
                area,
                ColorScaleRule(
                    start_type="num", start_value=-1, start_color="F28E8E",
                    mid_type="num", mid_value=0, mid_color="FFFFFF",
                    end_type="num", end_value=1, end_color="6FA8F5",
                ),
            )
        else:
            chart = LineChart() if figure.style == "line" else BarChart()
            if figure.style == "hbar":
                chart.type = "bar"
                chart.x_axis.scaling.orientation = "maxMin"  # first name at the top
            chart.title = ILLEGAL_CHARACTERS_RE.sub("", figure.title)[:200]
            chart.add_data(
                Reference(self.sheet, min_col=2, max_col=width, min_row=top, max_row=bottom),
                titles_from_data=True,
            )
            chart.set_categories(
                Reference(self.sheet, min_col=1, min_row=top + 1, max_row=bottom)
            )
            # openpyxl hides the axes unless told otherwise.
            if figure.style == "line":
                for series in chart.series:
                    series.smooth = False  # a curve would show values that never happened
            chart.x_axis.delete = False
            chart.y_axis.delete = False
            if len(figure.series) == 1:
                chart.legend = None
            chart.width, chart.height = 22, 9
            self.sheet.add_chart(chart, f"A{self.row + 1}")
            self.row += 20
        if figure.note:
            self.line(figure.note)
        self.gap()


def _sheet_name(title: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\']", " ", ILLEGAL_CHARACTERS_RE.sub("", title)).strip()[:28]
    base = base or "Analysis"
    name, number = base, 2
    while name.lower() in used:
        name, number = f"{base} {number}", number + 1
    used.add(name.lower())
    return name


def _widths(sheet: Worksheet) -> None:
    """Default widths, leaving any column already widened for long text."""
    for column in range(1, max(sheet.max_column, 8) + 1):
        letter = get_column_letter(column)
        if sheet.column_dimensions[letter].width != WIDE:
            sheet.column_dimensions[letter].width = 28 if column == 1 else 18


def render(content: ReportContent, made: datetime) -> bytes:
    book = Workbook()
    first = book.active
    first.title = "Summary"
    page = _Sheet(first)
    page.line(content.title, bold=True, size=16)
    page.line("Dataset", content.dataset_name)
    page.line("Worksheet", content.sheet_name)
    page.line("Rows", content.rows)
    page.line("Columns", content.columns)
    page.line("Question", content.question)
    page.line("Question read by", "Gemini" if content.planned_by == "gemini" else "Built-in rules")
    page.line("Made (UTC)", f"{made:%Y-%m-%d %H:%M}")
    page.gap()
    page.line("Key figures", bold=True, size=13)
    for kpi in content.kpis:
        page.line(kpi.label, kpi.value, kpi.note)
    sections = [
        ("Summary", content.summary),
        ("Summary written by Gemini", [content.narrative] if content.narrative else []),
        ("Recommendations", content.recommendations),
        ("Data quality findings", content.quality_findings),
        ("Choices made for you", content.assumptions),
        ("Limitations", content.limitations),
        ("How it was made", content.method),
    ]
    for heading, lines in sections:
        if lines:
            page.gap()
            page.line(heading, bold=True, size=13)
            for line in lines:
                page.paragraph(line)
    _widths(first)

    used = {"summary"}
    for block in content.blocks:
        sheet = book.create_sheet(_sheet_name(block.title, used))
        page = _Sheet(sheet)
        page.line(block.title, bold=True, size=14)
        page.line(f"Rows used: {block.rows_used:,} of {block.rows_total:,}")
        for finding in block.findings:
            page.paragraph(finding)
        page.gap()
        page.table(block.table)
        page.gap()
        if block.figure:
            page.figure(block.figure)
        for part in block.parts:
            page.line(part.title, bold=True)
            if part.table:
                page.table(part.table)
                page.gap()
            if part.figure:
                page.figure(part.figure)
        _widths(sheet)

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
