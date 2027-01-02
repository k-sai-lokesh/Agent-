"""The PDF report, drawn with reportlab. Charts are vectors, so they stay sharp in print."""

import io
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from app.compat import ensure_pillow

ensure_pillow()

from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart  # noqa: E402
from reportlab.graphics.charts.legends import Legend  # noqa: E402
from reportlab.graphics.charts.linecharts import HorizontalLineChart  # noqa: E402
from reportlab.graphics.shapes import Drawing  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import (  # noqa: E402
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.analytics.common import fmt  # noqa: E402
from app.schemas.analytics import ResultTable  # noqa: E402
from app.schemas.reports import Figure, ReportContent  # noqa: E402

FONTS = Path(__file__).parent / "fonts"
FONT, BOLD = "DejaVu", "DejaVu-Bold"
MAX_ROWS = 25
COLUMNS_PER_PIECE = 7
MAX_COLUMNS_IN_ONE = 9  # splitting just past seven would leave a nearly empty second piece
MARGIN = 16 * mm
WIDTH = A4[0] - 2 * MARGIN
NAVY = colors.HexColor("#1F3A8A")
GRID = colors.HexColor("#CBD5E1")
SERIES = [colors.HexColor(c) for c in ("#257DE0", "#F47230", "#94A3B8", "#94A3B8")]
NEGATIVE = colors.HexColor("#D64545")

pdfmetrics.registerFont(TTFont(FONT, str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont(BOLD, str(FONTS / "DejaVuSans-Bold.ttf")))
pdfmetrics.registerFontFamily(FONT, normal=FONT, bold=BOLD, italic=FONT, boldItalic=BOLD)
_GLYPHS = pdfmetrics.getFont(FONT).face.charToGlyph


def _style(name: str, size: float, font: str = FONT, **extra) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=size * 1.35, **extra)


TITLE = _style("title", 17, BOLD, textColor=NAVY, spaceAfter=4)
H2 = _style("h2", 13, BOLD, textColor=NAVY, spaceBefore=12, spaceAfter=4, keepWithNext=True)
H3 = _style("h3", 10.5, BOLD, spaceBefore=8, spaceAfter=3, keepWithNext=True)
BODY = _style("body", 10)
BULLET = _style("bullet", 10, leftIndent=12, bulletIndent=2)
SMALL = _style("small", 8.5, textColor=colors.HexColor("#475569"))
CELL = _style("cell", 8)
CELL_HEAD = _style("cellhead", 8, BOLD, textColor=colors.white)


class _Text:
    """Every piece of text goes through here: escaped, and limited to what the font has."""

    def __init__(self) -> None:
        self.missing = False

    def clean(self, value: object) -> str:
        kept = []
        for char in str(value):
            if char.isprintable() and ord(char) in _GLYPHS:
                kept.append(char)
            elif char.isspace():
                kept.append(" ")
            else:
                kept.append("?")
                self.missing = True
        return "".join(kept)

    def paragraph(self, value: object, style: ParagraphStyle = BODY, **extra) -> Paragraph:
        # reportlab reads markup, including tags that load files. Data is never markup.
        return Paragraph(escape(self.clean(value)), style, **extra)


def _cell(value: object, kind: str) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        value = value.removesuffix(" 00:00:00")  # a date with no time of day
        return value if len(value) <= 300 else value[:297] + "..."
    if kind == "percent":
        return f"{value:.1f}%"
    if kind == "p_value":
        return "<0.001" if value < 0.001 else f"{value:.3f}"
    if kind == "integer":
        return f"{value:,.0f}"
    return fmt(value)


def _grid(rows: list[list], widths: list[float], header: bool = True) -> Table:
    style = [
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    table = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    table.setStyle(TableStyle(style))
    return table


def _table(text: _Text, table: ResultTable) -> list:
    """A wide table is cut into pieces, each repeating the first column."""
    if not table.rows:
        return []  # a heading with nothing under it says nothing
    story: list = []
    shown = table.rows[:MAX_ROWS]
    count = len(table.columns)
    step = MAX_COLUMNS_IN_ONE - 1 if count <= MAX_COLUMNS_IN_ONE else COLUMNS_PER_PIECE - 1
    for start in range(1, max(count, 2), step):
        wanted = [0, *range(start, min(start + step, count))]
        head = [text.paragraph(table.columns[i].label, CELL_HEAD) for i in wanted]
        body = [
            [text.paragraph(_cell(row[i], table.columns[i].format), CELL) for i in wanted]
            for row in shown
        ]
        # Columns holding sentences get more room than columns holding numbers.
        sizes = [
            max([len(table.columns[i].label)] + [len(_cell(r[i], table.columns[i].format))
                                                 for r in shown])
            for i in wanted
        ]
        # Never so narrow that a word of the heading is broken in two.
        words = [max(map(len, table.columns[i].label.split()), default=0) + 3 for i in wanted]
        weights = [min(max(size, word, 7), 45) for size, word in zip(sizes, words)]
        widths = [WIDTH * weight / sum(weights) for weight in weights]
        story += [_grid([head, *body], widths), Spacer(1, 4)]
    if len(table.rows) > MAX_ROWS:
        story.append(
            text.paragraph(
                f"The first {MAX_ROWS} of {len(table.rows)} rows. The Excel file has them all.",
                SMALL,
            )
        )
    return story


def _short(label: str, limit: int) -> str:
    return label if len(label) <= limit else label[: limit - 3] + "..."


def _matrix(text: _Text, figure: Figure) -> list:
    head = [""] + [text.paragraph(_short(label, 18), CELL_HEAD) for label in figure.labels]
    rows = [head]
    shades = []
    for r, series in enumerate(figure.series, start=1):
        cells = [text.paragraph(series.name, CELL)]
        for c, value in enumerate(series.values, start=1):
            cells.append("" if value is None else f"{value:+.2f}")
            if value is not None:
                end = colors.HexColor("#6FA8F5" if value >= 0 else "#F28E8E")
                shade = colors.linearlyInterpolatedColor(colors.white, end, 0, 1, min(abs(value), 1))
                shades.append(("BACKGROUND", (c, r), (c, r), shade))
        rows.append(cells)
    table = _grid(rows, [WIDTH / len(head)] * len(head))
    table.setStyle(TableStyle(shades + [("FONTNAME", (1, 1), (-1, -1), FONT),
                                        ("FONTSIZE", (1, 1), (-1, -1), 8)]))
    return [table]


def _axes(chart, text: _Text, names: list[str]) -> None:
    chart.categoryAxis.categoryNames = [text.clean(n) for n in names]
    chart.categoryAxis.labels.fontName = FONT
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.labels.fontName = FONT
    chart.valueAxis.labels.fontSize = 7
    chart.valueAxis.labelTextFormat = lambda v: fmt(round(v, 4))
    chart.valueAxis.visibleGrid = True
    chart.valueAxis.gridStrokeColor = GRID


def _chart(text: _Text, figure: Figure) -> Drawing:
    values = [list(s.values) for s in figure.series]
    legend = len(figure.series) > 1
    if figure.style == "hbar":
        height = max(110, 16 * len(figure.labels) * max(1, len(values) * 0.6) + 30)
        chart = HorizontalBarChart()
        drawing = Drawing(WIDTH, height + (16 if legend else 0))
        chart.x, chart.y, chart.width, chart.height = 130, 20, WIDTH - 150, height - 28
        _axes(chart, text, [_short(label, 28) for label in figure.labels])
        chart.categoryAxis.reverseDirection = 1  # first name at the top
        chart.categoryAxis.labels.dx = -4
        # Keep names at the left edge even when some bars go below zero.
        chart.categoryAxis.labelAxisMode = "low"
    else:
        height = 190
        drawing = Drawing(WIDTH, height + (16 if legend else 0))
        chart = HorizontalLineChart() if figure.style == "line" else VerticalBarChart()
        chart.x, chart.y, chart.width, chart.height = 55, 28, WIDTH - 70, height - 40
        every = max(1, -(-len(figure.labels) // 10))  # about ten labels fit
        _axes(chart, text, [_short(n, 16) if i % every == 0 else ""
                            for i, n in enumerate(figure.labels)])
        chart.categoryAxis.labelAxisMode = "low"
    chart.data = values

    if figure.style == "line":
        for i, series in enumerate(figure.series):
            chart.lines[i].strokeColor = SERIES[i % len(SERIES)]
            chart.lines[i].strokeWidth = 1.6
            if series.name in ("Low", "High"):
                chart.lines[i].strokeDashArray = (3, 2)
                chart.lines[i].strokeWidth = 0.9
    else:
        chart.valueAxis.forceZero = True  # a bar's length must mean its value
        for i, series in enumerate(figure.series):
            chart.bars[i].fillColor = SERIES[i % len(SERIES)]
            chart.bars[i].strokeColor = None
            for j, value in enumerate(series.values):
                if value is not None and value < 0:
                    chart.bars[(i, j)].fillColor = NEGATIVE
    drawing.add(chart)

    if legend:
        key = Legend()
        key.x, key.y = 55, drawing.height - 4
        key.fontName, key.fontSize = FONT, 7
        key.alignment = "right"
        key.columnMaximum = 1
        key.dxTextSpace = 4
        key.deltax = 80
        key.colorNamePairs = [
            (SERIES[i % len(SERIES)], text.clean(s.name)) for i, s in enumerate(figure.series)
        ]
        drawing.add(key)
    return drawing


def _figure(text: _Text, figure: Figure) -> list:
    story = [text.paragraph(figure.title, H3)]
    if figure.style == "matrix":
        story += _matrix(text, figure)
    elif any(v is not None for s in figure.series for v in s.values):
        story.append(_chart(text, figure))
    if figure.note:
        story.append(text.paragraph(figure.note, SMALL))
    return story


def _bullets(text: _Text, heading: str, lines: list[str]) -> list:
    if not lines:
        return []
    return [text.paragraph(heading, H2)] + [
        text.paragraph(line, BULLET, bulletText="•") for line in lines
    ]


def render(content: ReportContent, made: datetime) -> bytes:
    text = _Text()
    read_by = "Gemini" if content.planned_by == "gemini" else "the built-in rules"
    story = [
        text.paragraph(content.title, TITLE),
        text.paragraph(
            f"{content.dataset_name} ({content.sheet_name}) · {content.rows:,} rows, "
            f"{content.columns} columns · made {made:%d %B %Y} by AgentIQ",
            SMALL,
        ),
        text.paragraph(f"Question: “{content.question}”, read by {read_by}.", SMALL),
        Spacer(1, 8),
    ]
    if content.kpis:
        per_row = 3
        for start in range(0, len(content.kpis), per_row):
            cells = [
                [text.paragraph(k.label, SMALL), text.paragraph(k.value, H3),
                 text.paragraph(k.note, SMALL)]
                for k in content.kpis[start : start + per_row]
            ]
            cells += [""] * (per_row - len(cells))
            story.append(_grid([cells], [WIDTH / per_row] * per_row, header=False))

    story += _bullets(text, "Summary", content.summary)
    if content.narrative:
        story += [
            text.paragraph("Summary written by Gemini", H2),
            text.paragraph(content.narrative),
            text.paragraph(
                "Its figures were checked against the results. The wording was not.", SMALL
            ),
        ]
    story += _bullets(text, "Recommendations", content.recommendations)
    story += _bullets(text, "Data quality findings", content.quality_findings)

    for block in content.blocks:
        story.append(text.paragraph(block.title, H2))
        story += [text.paragraph(f, BULLET, bulletText="•") for f in block.findings]
        if block.figure:
            story += _figure(text, block.figure)
        story += [Spacer(1, 6), *_table(text, block.table)]
        for part in block.parts:
            story.append(text.paragraph(part.title, H3))
            if part.figure:
                story += _figure(text, part.figure)
            if part.table:
                story += _table(text, part.table)
        story.append(
            text.paragraph(f"Rows used: {block.rows_used:,} of {block.rows_total:,}.", SMALL)
        )

    story += _bullets(text, "Choices made for you", content.assumptions)
    story += _bullets(text, "Limitations", content.limitations)
    story += _bullets(text, "How it was made", content.method)
    if text.missing:
        story.insert(
            3,
            text.paragraph(
                "Some characters are shown as ? because the PDF font does not have them. The "
                "Excel file keeps them.",
                SMALL,
            ),
        )

    def footer(canvas, document) -> None:
        canvas.setFont(FONT, 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(A4[0] - MARGIN, 9 * mm, f"Page {document.page}")

    out = io.BytesIO()
    SimpleDocTemplate(
        out, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN,
        bottomMargin=MARGIN, title=text.clean(content.title), author="AgentIQ",
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
