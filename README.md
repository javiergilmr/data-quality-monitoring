# data-quality-monitoring

Measures how well a validation engine detects data errors. It generates a synthetic retail dataset in two versions
(clean, and dirty with known anomalies), processes it through Bronze, Silver and Gold layers, and produces a
Before & After report with precision, recall, false positives and false negatives.

## Results

Reference run: 500 households, seed 42, 39,107 injected anomalies.

| | No controls | Validated | Clean (truth) |
|---|---:|---:|---:|
| Sales | $2.29M (+14.4%) | $1.90M (−5.1%) | $2.01M |
| Distinct departments | 43 | 27 | 26 |

Overall precision is 0.943 and recall is 0.957, with no findings on the clean dataset. The weakest areas are
incorrect prices (precision 0.79, recall 0.79), invalid quantities (recall 0.80) and missing records
(precision 0.80). These figures are optimistic: see [Limitations](#limitations).

## How it works

```mermaid
flowchart LR
  R[dunnhumby<br/>read only] --> P[Aggregate profile] --> C[Clean dataset]
  C --> I[Anomaly injector] --> D[Dirty dataset]
  I --> T[ground_truth.csv]
  D --> B[Bronze<br/>as delivered] --> V{Rules} --> S[Silver]
  V --> Q[Quarantine]
  S --> G[Gold KPIs] --> H[Before & After report]
  V --> E[Precision / recall]
  T --> E
  E --> H
```

Built with Python, DuckDB, NumPy and Parquet. No database server is needed.

| Module | Content |
|---|---|
| `dqm/schema.py` | Data contract: columns, types, keys, references |
| `dqm/profile.py` | Aggregate statistics of the reference dataset |
| `dqm/generate.py` | Clean dataset, valid domains and control totals |
| `dqm/inject.py` | Dirty dataset and ground truth |
| `dqm/engine.py` | Bronze, rules, Silver and quarantine. It never reads the ground truth |
| `dqm/gold.py`, `evaluate.py`, `report.py` | KPIs, metrics and the HTML report |

## Getting started

Requires Python 3.12 or later and your own copy of *dunnhumby – The Complete Journey* as the reference.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
$env:DQM_SOURCE_DIR = "C:\path\to\dunnhumby_complete_journey"   # or edit config\pipeline.toml
.venv\Scripts\python -m dqm profile    # once: learns aggregate statistics
.venv\Scripts\python -m dqm run        # generates, injects, validates, evaluates and writes the report
.venv\Scripts\python -m pytest         # does not need dunnhumby
```

The report is written to `reports/before_after.html`, in English with a Spanish toggle.

Anomaly rates live in `config/pipeline.toml` and can be overridden on the command line:

```powershell
.venv\Scripts\python -m dqm run --rate null_value=0.05 --rate orphan_fk=0
```

A rate is the share of eligible rows of each table. For `schema_change` it is the share of tables.

## What is detected

| Anomaly | Rule | Handling in Silver |
|---|---|---|
| Duplicate records | Identical row with a complete key | The copy is removed |
| Null values, invalid types, orphan foreign keys | Data contract | Facts: quarantine. Dimensions: the cell is blanked |
| Invalid dates | Calendar range, `DAY` against `WEEK_NO` | Same as above |
| Incorrect prices | Unit price against the product median | Quarantine |
| Invalid quantities | Negative, zero with a charge, far above the usual | Quarantine |
| Inconsistent categories | Matches the domain when case and punctuation are ignored | Corrected |
| Unexpected values | Outside the domain | Quarantine or blank cell |
| Missing records | Fewer rows than the control total | Reported only |
| Schema changes | Header against the contract, recovering renamed columns | Reported and mapped |

## Limitations

- The injector and the engine belong to the same project, and some rules were tuned after the first results. The
  metrics are a ceiling and do not predict performance on real errors.
- Several subtle errors stay within the thresholds.
- A small quantity error may be reported as a price error.
- Detecting missing records depends on control totals delivered by the source system.

## Data

The reference dataset is only read. The profile, datasets, layers and reports are derived from it, are stored in
`data/` and `reports/`, and **are not published**. This project is not affiliated with dunnhumby.
