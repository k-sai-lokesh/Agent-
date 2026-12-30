# Phase 5 explained (interview notes)

## Short version

Eight analysis tools run real calculations on an uploaded file and return the same shape of
answer: sentences, a table, a chart and warnings. Only tools on a fixed list can run, and their
inputs are checked first.

## How one request travels

```text
Analyze page
  -> POST /api/analytics/run   {dataset_id, sheet, tool, params}
  -> signed in? rate limit? is this your dataset?   (DatasetLoader)
  -> registry: is the tool on the list? are the params valid?
  -> the tool calculates with pandas and SciPy
  -> ToolResult: findings, table, chart, notes, rows used
```

The form on screen is generated from each tool's parameter model, so a new tool needs no new
screen code.

## The tools

| Tool | What it does | Method |
|---|---|---|
| Summary statistics | One row per number column | sum, mean, median, mode, std, variance, quartiles |
| Distribution | How often values occur | counts, or a histogram of at most 30 ranges |
| Group and rank | A measure per category | group by, then total, average, median, min, max or count |
| Trend over time | A measure per period | day to year, empty periods shown as gaps |
| Compare two periods | Last period against the one before | change, change %, share of the change per group |
| Correlation | Which numbers move together | Pearson or Spearman |
| Unusual values | Rows far from the rest | 1.5 x IQR, or robust z-score |
| Test group differences | More than chance? | Welch and Mann-Whitney (2 groups), ANOVA and Kruskal-Wallis (3 to 10) |

## Files

| Path | Job |
|---|---|
| `backend/app/analytics/registry.py` | The list of allowed tools |
| `backend/app/analytics/descriptive.py` | The four "what happened" tools |
| `backend/app/analytics/diagnostic.py` | The four "why" tools |
| `backend/app/analytics/periods.py` | Months, quarters and unfinished periods |
| `backend/app/analytics/common.py` | Column checks and number formatting |
| `backend/app/schemas/analytics.py` | The shape of a request and a result |
| `backend/app/api/analytics.py` | The two endpoints |
| `frontend/src/pages/AnalyzePage.tsx` | Choose dataset and tool |
| `frontend/src/analytics/` | The form, charts and result table |

## Ideas worth explaining

**Why an allowlist?** Later a language model will choose what to run. It can only pick a tool name
and fill in checked parameters. It never writes Python or SQL, so it cannot read other files or
run commands.

**Mean or median?** The mean is pulled by a few large values; the median is not. In the sales
sample the mean revenue is 1,894.59 and the median 677.18, because laptops are expensive.

**What is a p-value?** If the groups were really alike, how often would chance alone give a
difference at least this large. Below 0.05 is the usual line. It is not the size of the
difference, so Cohen's d is shown too.

**Why two tests?** Welch's t-test compares averages. Mann-Whitney compares ranks and is not thrown
off by extreme values. When they disagree, the result says so.

**Does correlation show cause?** No. In the sales sample, price and revenue correlate strongly
because revenue is calculated from price.

**Unfinished periods.** Comparing half a quarter with a whole one looks like a collapse. When the
latest period is not complete, it is left out and a note says so.

## How it was checked

Tests use small tables whose answers were worked out by hand. Totals, means, medians,
correlation and group averages for the sample files were also recounted without pandas. Random
inputs were used to find crashes: very large numbers caused some, and are now refused.

## Known limits

- Questions cannot be typed in plain language yet (Phase 9).
- Two periods means the last two. You cannot pick any two.
- One dataset and one worksheet at a time.
- Results are not saved. Report history comes with Phase 11.
- Group tests assume rows are independent, and many tests run one after another raise the chance
  of a false alarm.
- "Unusual" depends on the rule. Lopsided columns such as revenue have many such values.
