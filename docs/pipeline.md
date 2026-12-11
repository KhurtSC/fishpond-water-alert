# Data pipeline

The pipeline reads water readings from CSV files, refuses bad rows, finds unsafe values and saves the result. Six stages run in a fixed order. Each stage is a class with a `run()` method, and `run_pipeline()` in `pipeline/run.py` runs them.

```mermaid
flowchart LR
    A[CSV files] --> B[Acquire]
    B --> C[Validate]
    C --> D[Clean]
    D --> E[Process: alerts]
    L[(Limits)] --> E
    E --> F[Store]
    F --> G[Serve: summary]
    F --> DB[(Database)]
    C -. rejected rows .-> H[Run log]
    D -. duplicates .-> H
    H --> P[Pipeline page]
    DB --> W[Dashboard]
    O[Open-Meteo API] --> S[Weather service: kept for 30 minutes]
    S --> W
```

The weather is not a stage. The Dashboard asks for it separately, so the pipeline also works when Open-Meteo is down.

## How to run it

- **Terminal:** `python -m pipeline.run`
- **Browser:** log in as an operator, open **Pipeline** and press **Run now**

Both read every CSV file in `data/raw`, including its subfolders. Both use the limits saved on the Limits page.

## Stages

| Stage | File | Goes in | Comes out | What can go wrong |
|---|---|---|---|---|
| 1. Acquire | `pipeline/acquire.py` | CSV file or folder | List of rows as text | The file is missing, cannot be read or lacks a column. The run stops |
| 2. Validate | `pipeline/validate.py` | Rows as text | Rows with real numbers and dates | A value is missing, not a number or impossible. The row is left out with a reason |
| 3. Clean | `pipeline/clean.py` | Valid rows | Rows without duplicates | The same pond and time appear twice. The first row is kept, and the other gets a reason |
| 4. Process | `pipeline/process.py` | Unique rows and the limits | Rows, each with its list of alerts | An unsafe value is not an error. It adds an alert |
| 5. Store | `pipeline/store.py` | Rows with alerts | The same rows, saved in the database and in `data/processed/readings.csv` | The pond does not exist, so the row gets a reason. If the file or database cannot be written, the run stops |
| 6. Serve | `pipeline/serve.py` | Saved rows | `data/processed/summary.json` with the totals | The file cannot be written. The run stops |

When a stage fails, the log keeps the error message and the later stages do not run.

## Impossible values and unsafe values

These are two different checks:

| Measure | Impossible, row is left out | Unsafe, row is saved with an alert |
|---|---|---|
| pH | below 0 or above 14 | below 6.5 or above 8.5 |
| Dissolved oxygen (mg/L) | below 0 or above 30 | below 4 |
| Temperature (°C) | below 0 or above 50 | below 22 or above 32 |
| Salinity (ppt) | below 0 or above 60 | above 25 |

The unsafe values are the starting limits. Operators can change them. The [README](../README.md#alert-limits) lists the sources.

## Example run

This is the result for `data/raw/readings.csv`, which has 25 rows:

| Stage | In | Out | Left out |
|---|---|---|---|
| Acquire | 25 | 25 | 0 |
| Validate | 25 | 23 | 2 |
| Clean | 23 | 22 | 1 |
| Process | 22 | 22 | 0 |
| Store | 22 | 22 | 0 |
| Serve | 22 | 22 | 0 |

Reasons in the log:

- Pond 3 at 2026-12-06 06:00: ph must be from 0 to 14
- Pond 4 at 2026-12-06 06:00: dissolved_oxygen must be a number
- Pond 1 at 2026-12-01 06:00 is a duplicate

Two of the saved readings raise an alert: pond 1 has low oxygen (2.0 mg/L) and pond 2 has a high pH (9.4).

Running the same file again adds nothing twice, because the database allows only one reading per pond and time. The counts stay the same, since they show the rows that passed through each stage.

## Run log

Every run saves its start time and, for each stage, the status, rows in, rows out, rows left out and run time. The log also keeps the reasons. It is stored in the `pipeline_runs` table, shown on the Pipeline page and written to `data/processed/last_run.json`.

## Readings typed in or uploaded in the browser

The reading form and the **Upload CSV** page do not run the six stages. They use the same validation rules, alert rules and save function, so the result is the same.
