# RetailIQ on Databricks: migration from Snowflake

RetailIQ's warehouse layer was built on Snowflake (raw tables loaded by Python, dbt for staging and marts). This branch
moves that layer to a Databricks lakehouse: Auto Loader into Bronze, the same dbt project into Silver and Gold, and an
automated reconciliation that checks every table against the source files. It runs as one Databricks Job defined in git.

This is a personal portfolio project on **Databricks Free Edition** (serverless compute, non-commercial use). The data is
public retail sales data plus the project's own model outputs. The running decision log with every error message is in
[`MIGRATION_NOTES.md`](../MIGRATION_NOTES.md).

## Architecture

```
laptop: 8 CSV files + source_manifest.json (row counts, keys, control totals)
   │  databricks fs cp
   ▼
retailiq.landing.files      volume, one folder per source (sales/, stores/, ml/stockout_risk/, ...)
   │  Auto Loader (cloudFiles, availableNow), one checkpoint per table
   ▼
retailiq.bronze             8 tables, all columns as received (strings) + _source_file, _ingested_at, _rescued_data
   │  dbt build: cast types, rename columns, keep one row per key (Delta tables)
   ▼
retailiq.silver             stg_sales, stg_stores, stg_features, stg_inventory, stg_demand_forecasts,
                            stg_sales_anomalies, stg_stockout_risk, int_sales_features
   │  dbt build (marts)
   ▼
retailiq.gold               dim_date, dim_store, fact_sales, fact_demand, fact_inventory,
                            fact_forecast, fact_anomalies, fact_stockout_risk
   │  02_reconcile
   ▼
retailiq.ops.recon_results  one PASS/FAIL row per check per run; any FAIL fails the Job
```

Job `retailiq_pipeline` (Databricks Asset Bundle, `databricks.yml` + `databricks/resources/retailiq_job.yml`):
`bronze_ingest` → `dbt_build` → `reconcile`, failure email to the workspace user, run on demand.

## Snowflake to Databricks mapping

| Snowflake version | Databricks version |
|---|---|
| `RETAILIQ_DB.RAW`, `RETAILIQ_DB.ML` (Python loader, truncate and reload) | `retailiq.bronze` (Auto Loader, incremental, file-level checkpoints) |
| Loader renamed columns at load time (`IsHoliday` → `IS_HOLIDAY`, `Type` → `STORE_TYPE`) | Bronze keeps source names; dbt staging renames |
| `SOURCE_FILE`, `LOADED_AT` added by the loader | `_source_file` (from `_metadata.file_path`), `_ingested_at` |
| `STAGING` schema (dbt views; ML marts read `ML` tables directly) | `retailiq.silver` (Delta tables; every Gold table reads Silver) |
| `MARTS` schema (dbt tables) | `retailiq.gold` (Delta tables) |
| Virtual warehouse `RETAILIQ_WH` | Serverless SQL warehouse (dbt) and serverless job compute (notebooks) |
| Airflow DAG (optional layer) | Databricks Job in an Asset Bundle |
| No automated reconciliation | `retailiq.ops.recon_results`, 72 checks per run |

## Run it

Prerequisites: a Databricks workspace, the Databricks CLI signed in (`databricks auth login`), and the CSVs under `data/`.

```bash
python scripts/build_source_manifest.py                      # control totals from the CSVs
databricks fs cp data/source_manifest.json dbfs:/Volumes/retailiq/landing/files/source_manifest.json --overwrite
databricks bundle deploy
databricks bundle run retailiq_pipeline
```

`databricks/sql/setup_catalog.sql` creates the catalog, schemas, and volume (re-runnable). For dbt from a laptop, copy
`dbt_retailiq/profiles.yml.example`; its default target is `databricks`.

## What broke moving dbt from Snowflake to Databricks

Three errors stopped the build; two problems built cleanly and were only caught by comparing values with the source.

| Snowflake SQL | What happened on Databricks | Fix |
|---|---|---|
| `::number` | `UNSUPPORTED_DATATYPE "NUMBER"` | `::int` (bare NUMBER is NUMBER(38,0) in Snowflake) |
| `::varchar` | `DATATYPE_MISSING_SIZE` | `::string` |
| `try_to_timestamp_ntz(x)` | `UNRESOLVED_ROUTINE` | `try_cast(x as timestamp_ntz)`, after checking all 1,692,942 values parse the same way |
| `::float` | **Built fine, wrong values.** Spark FLOAT is 32-bit, Snowflake FLOAT is 64-bit; sales summed 89 cents short of the source | `::double`; every total now matches the source to the cent |
| `dayofweek(d)` | **Built fine, wrong values.** Spark counts Sunday as 1, Snowflake's default as 0, so every row was one day off | `dayofweek(d) - 1` |

Every dbt test passed while the last two were wrong. The value checks in the reconciliation are what found them.

## Silver: one row per key

Bronze keeps everything it receives, duplicates included. Each Silver model casts the strings to types, renames
columns, and keeps one row per business key (`qualify row_number() over (partition by <key> order by _ingested_at desc)
= 1`), so a repeated delivery never reaches Gold. A uniqueness test on each key runs in `dbt build`. Silver is stored as
Delta tables, so cleaned data can be queried directly and Gold builds read it once instead of re-reading Bronze.

In the Snowflake version the three model-output tables skipped staging and cast types inside the marts. Here they have
Silver models (`stg_demand_forecasts`, `stg_sales_anomalies`, `stg_stockout_risk`), and every Gold table reads only
from Silver. Weather has no Silver model because nothing downstream uses it.

## Reconciliation

`databricks/notebooks/02_reconcile.py` compares each layer with the source and writes one row per check:

- **Bronze vs source (54 checks):** row count, distinct keys, measure sum, nulls, infinite values, and date range for all 8
  tables, against `source_manifest.json` built on the laptop from the original CSVs.
- **Gold vs source (18 checks):** row counts and sums for six tables, `fact_demand` row count equal to sales (the join
  must not add or drop rows), sales totals for each of 135 store-year groups, forecast rows per horizon, and one SHA-256
  hash per `fact_sales` key compared with Bronze through a full outer join.

Gold baselines are recomputed in pandas from the CSVs rather than queried from Snowflake, so checking the migration costs
no Snowflake compute.

**Results:** 72 of 72 PASS on the real data (2,127,606 source rows across 8 tables).

**Can it fail?** `02b_reconcile_test.py` copies `fact_sales`, deletes 10 rows, changes one value, and reconciles the copy.
It produces exactly four FAILs: row count (421,570 vs 421,560), sales total, 133 of 135 store-year totals, and 11
mismatched row hashes with their keys listed. Pointed at that copy with `fail_on_error`, the reconcile task fails the run.

## Bronze behavior, tested

| Test | Result |
|---|---|
| Run the ingest again | No new rows; checkpoints skip processed files (first load 1 min 39 s, rerun 32 s) |
| Same file delivered under a new name | Bronze doubles (421,570 → 843,140): Auto Loader tracks file names, not contents. Silver keeps one row per key, so Silver and Gold stay at 421,570 with the correct total; reconciliation fails only the two Bronze checks (row count, sum) and the Job stops |
| Same file name delivered again after deletion | Skipped: the checkpoint remembers every path it has processed, even after the file is gone |
| A new column appears | Stream stops once with `UNKNOWN_FIELD_EXCEPTION.NEW_FIELDS_IN_FILE`, then the rerun adds the column and loads the file |
| Literal `inf` in a numeric column | Kept as the string `inf` in Bronze (1,360 stockout scores where inventory is 0); becomes infinity at the staging cast and is counted separately in every sum |

## Free Edition constraints and how they shaped the build

| Constraint | Effect |
|---|---|
| Serverless compute only | Auto Loader uses `trigger(availableNow=True)`: each run processes what is waiting, then stops |
| Daily compute quota | Small data, no schedule on the Job, runs on demand |
| Default storage only | Files land in a Unity Catalog volume; no S3 bucket of my own is involved |
| 5 concurrent job tasks | The Job has 3 sequential tasks |

None of the quota limits were hit during the build.

## Not done yet

- The three real-time models (`stg_sales_events`, `fact_realtime_sales`, `fact_realtime_demand_signal`) are disabled:
  their event data exists only in Snowflake. A file-drop event stream into Auto Loader would bring them back.
- The Job's failure email is configured but has not been triggered.
- On this branch the dbt project targets Databricks only. The Snowflake version is unchanged on `main`.
