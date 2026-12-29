# Phase 3 explained (interview notes)

## Short version

A signed-in user uploads a CSV or Excel file. The server checks it, works out the header and
the type of every column, stores the original file unchanged, and saves what it found in the
database. Every number on the Datasets page comes from that real processing.

## How an upload flows

```text
UploadPanel -> services/datasets.ts -> POST /api/datasets/upload
  -> UploadLimit: refuse an oversized body while it is still arriving
  -> signed in? rate limit, dataset quota
  -> copy to a temporary file, check the extension matches the content
  -> parse_file: rows -> header -> column types
  -> move the file to storage/<user id>/<dataset id>.<ext>
  -> save datasets, dataset_sheets, dataset_columns (on failure, remove the file)
```

## Files

| Path (under `backend/app/`) | Job |
|---|---|
| `data_processing/readers.py` | CSV and Excel files into rows of text; encoding, delimiter, limits |
| `data_processing/parse.py` | Title rows, header, column names, uneven rows |
| `data_processing/column_types.py` | Is a column numeric, date, boolean, categorical or text? |
| `data_processing/preview.py` | Table values into JSON |
| `storage/files.py` | Where files live on disk |
| `services/datasets.py` | Create, search, delete; every query filtered by owner |
| `services/dataset_loader.py` | The only approved way for analytics to read a dataset |
| `security/upload_limit.py` | Size limit on the request body |
| `api/datasets.py` | HTTP endpoints |

In the frontend, `pages/DatasetsPage.tsx` puts together the three parts in `datasets/`.

## The algorithms

**Finding the delimiter.** Try comma, semicolon, tab and `|` on the first 200 rows. Prefer the one
that gives the same number of columns on almost every row and matches the first row. If several
rows split but none splits consistently, say so instead of guessing.

**Finding the header.** Column names are words. If the first row holds numbers or dates (years
excepted), it is data and columns are numbered. The user can override this.

**Column types.** A column is converted only if **every** non-missing value fits. One stray word
keeps the column as text, with a warning that names the word. So no value is silently lost.

## Questions you may be asked

**Why not just use `pandas.read_csv`?**
It guesses quietly. It can treat "NA" (North America) as missing, drop the leading zeros of a
postcode, or read a badly delimited file as one column. Here each decision is explicit, tested
and shown to the user. pandas still holds and computes the data.

**Why keep the original file instead of saving a cleaned table?**
The raw data stays intact, and parsing is repeatable: same bytes and settings, same result.
Because parsing takes seconds for large files, the last three are cached in memory.

**What makes the upload safe?**
The server invents the stored file name, so `../../etc/passwd` cannot reach the disk. The content
must match the extension. Size, rows, columns, cells and sheets are limited. Excel files are
checked for huge unpacked size, and `defusedxml` guards against hostile XML. Formulas are never
run.

**How is one user's data kept from another?**
Every query filters by `user_id`, and someone else's ID returns 404. `DatasetLoader` needs the
user ID as well as the dataset ID, so agents built later cannot skip the check.

**Why a separate table for worksheets?**
One Excel file holds several tables, each with its own rows and columns.

## Known limits

- Files are on the server's own disk. Many free hosts erase it on restart, so deployment
  (Phase 12) needs persistent storage.
- Parsing happens during the request: about 6 seconds for 200,000 rows and 10 columns on the
  development machine. A background queue would be the next step.
- The cache and rate limits are per server process.
- Excel formulas are read as their last saved result. A file written by a program that never
  calculated them shows those cells as missing.
- Dates like 03/04/2026 are read as day/month, with a warning.
- Password-protected workbooks are refused.
- No dataset versions, comparison or joins yet.
