# Phase 11: charts and reports

## What was added

- The last two of the ten agents: **Visualization** (chooses charts and key figures) and
  **Report writer** (puts the findings together).
- A **Reports** page: make a full report on a dataset, preview it, search, download, delete.
- A **Make a report** button under every answer on the Ask page. Asking "... as a PDF" also works.
- Downloads as **PDF**, **Excel** (with real Excel charts), **CSV** and **JSON**.

## How the files connect

| File | Job |
|---|---|
| `backend/app/agents/reporting.py` | The two agents, as LangGraph nodes |
| `backend/app/reports/visualize.py` | Picks the chart style and the key figures |
| `backend/app/reports/build.py` | Gathers the checked results into one document |
| `backend/app/services/reports.py` | Saves, finds and searches reports, always by owner |
| `backend/app/reports/pdf.py`, `excel.py`, `plain.py` | Turn the document into a file |
| `backend/app/api/reports.py` | `/api/reports` |
| `frontend/src/pages/ReportsPage.tsx`, `frontend/src/reports/` | The screen |

```mermaid
flowchart LR
  A[Analysts] --> R[Supervisor review] --> Q{Report asked for?}
  Q -- no --> E[Answer]
  Q -- yes --> V[Visualization] --> W[Report writer] --> S[(reports table)]
  S --> F[PDF / Excel / CSV / JSON on download]
```

## Interview questions

**Why do the report agents not compute anything?**
Every number already came from an analytics tool and passed the supervisor's check. The report
only copies them, so it cannot disagree with the answer on screen.

**Why store the content and not the files?**
One JSON document is the single source for four formats and the preview. Layout can improve
later without making old reports again, and no report files pile up on disk.

**Does a report change when the data changes?**
No. It is a record of what was found at that time. Deleting the dataset deletes its reports.

**How is a file made safe when the data is hostile?**
- PDF: reportlab reads markup inside text, including tags that load files, so all text is escaped.
- Excel: every text cell is typed as a string, so `=...` is shown, not run.
- CSV: cells starting with `=`, `+`, `-`, `@` get a leading apostrophe.
- The download name is built from letters and digits only.

A test uploads such values and opens all four files.

**How does the PDF show ₹?**
A DejaVu font is included with the code. It has no Devanagari or Chinese, so those show as `?`
in the PDF, with a note. The Excel file keeps them.

**How are the charts chosen?**
Time series are lines, a few short names are columns, many or long names are horizontal bars and
correlations are a shaded grid. Long series are cut to the latest 120 points or first 20 bars,
and the report says so.

**Why reportlab?**
It draws vector charts itself, needs no browser or system program, and installs with `pip` on
Windows. It imports Pillow at start-up; if Windows blocks Pillow, a small stand-in is used,
because these reports contain no pictures.

## Limits

- The PDF shows the first 25 rows of each table. Excel, CSV and JSON have every row the analysis
  returned.
- A full report runs up to eight analyses. What is possible depends on the columns: no date
  column means no trend or forecast.
- Documents are quoted in a report only when the question that made it asked about them.
- 100 reports per user.
