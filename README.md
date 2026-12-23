# Document Extraction Eval & SQLite Tracker

A lightweight evaluation harness for comparing document-parser outputs against a golden JSON dataset, classifying mismatch causes, and tracking pass rates across versions in SQLite.

## Features

- **Field-level diffing (`src/comparator.py`):** Compares expected vs. actual JSON dictionaries and tags failures as `NULL_VALUE`, `FORMAT_MISMATCH`, `MISSING_FIELD`, `NUMERIC_DISCREPANCY`, or `EXTRA_HALLUCINATED_FIELD`.
- **Version comparison (`src/extractors.py`):** Includes a baseline parser (`v1-baseline`) and a fixed version (`v2-fixed`) covering comma-formatted currency values, multiple date formats, and default optional fields, plus a REST extractor client (`call_rest_extractor`).
- **SQLite + pandas reporting (`src/db.py`):** Stores run summaries and per-case diffs in `eval_runs` and `eval_results` tables and queries version pass rates and error breakdowns with `pandas.read_sql_query`.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

Run both versions against the golden dataset and print the SQL summary:

```bash
python -m src.runner --dataset data/golden_dataset.json --db eval_history.db
```

Sample output compares `v1-baseline` (20% pass rate due to unstripped commas in currency values, un-normalized `DD/MM/YYYY` dates, and omitted default `tax`) against `v2-fixed` (100% pass rate).

## Tests

```bash
pytest -v
```
