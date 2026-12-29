# Phase 4 explained (interview notes)

## Short version

Every upload is checked for missing values, repeated rows, values of the wrong type,
inconsistent spelling and unusual numbers. The result is a score out of 100 whose every part
can be recounted by hand.

## The score

```text
score = 100 x completeness x uniqueness x validity x consistency
```

| Measure | Share of | that |
|---|---|---|
| Completeness | all cells | are filled |
| Uniqueness | rows | do not repeat an earlier row |
| Validity | filled cells | fit their column's type |
| Consistency | filled cells | are spelled like the rest ("North", not "north") |

Example: 5 rows and 3 columns, 1 empty cell, 1 repeated row, one "north" among "North":

```text
(14/15) x (4/5) x (14/14) x (13/14) = 0.693  ->  69.3
```

The score is rounded **down**, so 100 appears only when no problem at all was found. A file with
several worksheets is averaged by number of cells.

## Files

| Path | Job |
|---|---|
| `backend/app/data_processing/quality.py` | All the measuring and the score |
| `backend/app/schemas/quality.py` | The shape of a report |
| `backend/app/services/quality.py` | Check again and save |
| `backend/migrations/versions/0003_*.py` | The `dataset_quality_reports` table |
| `frontend/src/datasets/QualityPanel.tsx` | Score, four bars, findings |

The upload runs the check and saves the report with the dataset. Datasets uploaded before this
phase show a **Check quality** button.

## Outliers: the 1.5 x IQR rule

Sort a column. Q1 is the value a quarter of the way up, Q3 three quarters. IQR = Q3 - Q1.
A value below `Q1 - 1.5 x IQR` or above `Q3 + 1.5 x IQR` is called unusual. It is not checked for
columns with fewer than 10 values, or when IQR is 0.

## Questions you may be asked

**Why multiply instead of taking a weighted average?**
A weighted average needs weights, and any weights would be my own invention. Multiplying needs
none, and every problem lowers the score.

**Why do outliers not lower the score?**
An unusual value is often correct. In the sales sample, laptops are far dearer than notebooks,
so hundreds of prices are "unusual" and none is an error.

**Does a score of 100 mean the data is correct?**
No. It means these four checks found nothing. A wrong but well-formed number passes.

**Do you clean the data?**
No. Phase 4 only measures. The stored file is never changed.

## Known limits

- Multiplying treats the four kinds of problem as equally serious.
- Severity labels (high, medium, low) use fixed thresholds, such as more than 20% missing. They
  do not affect the score.
- Spelling checks cover capitals and spacing only, not typos such as "Nrth". Spaces at the start
  and end of a value are already removed when the file is read.
- Only mixed-type columns are checked for validity. There are no business rules, such as
  "age must be under 120".
- The IQR rule flags many values in lopsided columns.
