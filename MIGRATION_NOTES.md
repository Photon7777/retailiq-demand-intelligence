# Migration notes

Running log for moving RetailIQ from Snowflake to Databricks Free Edition.

## Phase 0 results
| Check | Result | Fallback chosen |
|---|---|---|
| 0.1 Workspace works | PASS (2026-12-16). `current_user()` returns the account email; `current_catalog()` returns `workspace`. Serverless Starter Warehouse, 2X-Small, started on first query. 1.4 s runtime. | n/a |
| 0.2 Can create a catalog | PASS (2026-12-16). `CREATE CATALOG IF NOT EXISTS retailiq;` returned OK. Plan's `retailiq.*` layout stands. | n/a |
| 0.3 Volume upload | PASS (2026-12-16). Created `retailiq.landing` and volume `retailiq.landing.files`. Catalog Explorer upload took `stores.csv` (533 B) and `stockout_risk.csv` (76,864,395 B, shown as 73.30 MB, binary units), sizes match the local files. Upload dialog says the CLI is only needed above 5 GB, so every RetailIQ file fits the UI. Test files sit at the volume root; A1 moves them into per-source folders. | n/a |
| 0.4 CLI auth | PASS (2026-12-16). Databricks CLI v1.31.0 (Homebrew, `databricks/tap`; first install failed until the Xcode Command Line Tools were updated). `databricks auth login` (OAuth in the browser, no personal access token) saved a profile; `databricks current-user me` returns the user. A token is only needed later for GitHub Actions. | n/a |
| 0.5 dbt from the laptop | PASS (2026-12-16). Installed `dbt-databricks` 1.9.8 next to `dbt-core`/`dbt-snowflake` 1.9.1 (pinned `~=1.9.0` so the Snowflake adapter keeps working). Added a `databricks` output to the gitignored `profiles.yml`: `auth_type: oauth`, catalog `retailiq`, schema `silver`, SQL warehouse http_path. `dbt debug --target databricks` → connection OK. | n/a |
| 0.6 PyPI from serverless | PASS (2026-12-16). `%pip install dbt-databricks` in a serverless notebook installed 38 packages (dbt-databricks 1.13.1). Databricks added it to the notebook environment. **Version gap:** laptop runs 1.9.8 (pinned to match dbt-snowflake 1.9.1); pin one version for both before the A6 Job runs dbt. | n/a |
| 0.7 Git folder | PASS (2026-12-16). Workspace → Create → Git folder cloned the public GitHub repo (branch `main`) into the user's Drafts folder, no GitHub credentials needed. `databricks-migration` is local only until pushed. | n/a |
| 0.8 Snowflake still alive? | PASS (2026-12-16). `test_snowflake_connection()` with `RETAILIQ_DEMO_MODE=false` (demo mode in `.env` skips Snowflake and returns OK without connecting, so the first test proved nothing) → connected to `RETAILIQ_DB.RAW` on `RETAILIQ_WH`. Row counts: RAW sales 421,570, inventory 421,570, features 8,190, weather 8,190, stores 45, sales_events 128,050; ML forecasts 424,901, anomalies 421,570, stockout 421,570; all 10 MARTS tables present (fact_sales 421,570, dim_date 182, dim_store 45). STAGING holds views only. | **No Snowflake queries from here on (cost).** Reconcile against the local CSVs plus pandas recomputation (A4 fallback). The row counts above are the Snowflake baseline already captured. `SALES_EVENTS` exists only in Snowflake, so A5 regenerates events locally instead of exporting them. |
| 0.9 Lakehouse Federation | SKIPPED (2026-12-16). Would put Snowflake credentials in Databricks and run Snowflake compute. | Not needed: no Snowflake baseline export at all. |

## Decision log
### 2026-12-16: Python imports taking minutes
- **What I tried:** `pip list`, `dbt --version`, importing the dbt adapters from the repo's `.venv`.
- **What happened / error:** commands hung; one import took 3 min 24 s wall time with under 2 s of CPU.
- **Why:** the repo lives in `~/Documents`, which iCloud Drive syncs, and iCloud had offloaded files (`ls -lO` showed `dataless` on `pandas/__init__.py`). Every import downloaded files one by one.
- **Fix:** let the files download (0 of 28,742 dataless afterwards); import now takes 1.6 s. Lasting fix: Finder → Keep Downloaded on the repo folder, or move the repo out of iCloud.
- **How I verified:** `find . -flags dataless | wc -l`, timed import before and after.
- **Interview angle:** wall time far above CPU time means waiting on I/O, not slow code; check the storage layer first.

### 2026-12-16: Keep Snowflake from billing during the migration
- **What I tried:** Phase 0 check 0.8 queried Snowflake (connection test, then `information_schema.tables`).
- **What happened:** the table listing auto-resumed `RETAILIQ_WH` (X-Small, 1 credit/hour, 60 s minimum per resume), about 0.02 credits. Snowflake usage had been charging me before, which is why `RETAILIQ_DEMO_MODE` is on in `.env`.
- **Why:** any query needing compute wakes a warehouse with `auto_resume = true`. `SHOW` commands and `ALTER WAREHOUSE ... SUSPEND` run on cloud services and don't.
- **Fix:** both warehouses confirmed `SUSPENDED` (auto-suspend 60 s); no tasks or pipes; Docker (local Airflow schedule) not running; demo mode stays on; dbt's default target switched from `dev` (Snowflake) to `databricks`, so a bare `dbt build` can't touch Snowflake. Reconciliation uses local CSVs instead of a Snowflake export.
- **How I verified:** `SHOW WAREHOUSES` / `SHOW TASKS IN ACCOUNT` / `SHOW PIPES IN ACCOUNT`; `dbt debug` with no `--target` reports adapter `databricks`.
- **Interview angle:** cost control is part of a migration: know what resumes compute, and make the cheap path the default.

### 2026-12-16: A1, files landed and source manifest built
- **What I did:** `databricks/sql/setup_catalog.sql` (catalog, five schemas, volume; re-runnable) run through the SQL Statements API. Uploaded the eight CSVs with `databricks fs cp` into one folder per source (`sales/`, `stores/`, `features/`, `inventory/`, `weather/`, `ml/demand_forecasts/`, `ml/sales_anomalies/`, `ml/stockout_risk/`); every remote size matches the local file byte for byte. `scripts/build_source_manifest.py` writes `data/source_manifest.json` (rows, distinct keys, measure sum, nulls, min/max date), uploaded to the volume root.
- **What happened:** `fs cp` failed until each folder existed (`fs mkdir` first). The first manifest showed `Stockout_Risk_Score` summing to `inf`: 1,360 rows have `Available_Inventory = 0`, so the score divides by zero. Finite scores run from -47.7 to 718,716 (a ratio, not a 0-1 score).
- **Fix:** the manifest sums finite values only and counts infinite ones in `measure_infinite`, which also keeps the JSON strict (no `Infinity` token). The ML output itself is out of scope.
- **How I verified:** keys checked unique with no nulls for all eight sources (forecasts need `Horizon_Days` in the key: 421,570 day-0 rows + 3,331 day-7 rows); `tests/test_source_manifest.py` covers duplicate keys, a null and an `inf`.
- **Open for A2:** how does Auto Loader's CSV reader treat the literal `inf` in that column? Check what lands in Bronze (value, null, or `_rescued_data`) before trusting the sum.
- **Interview angle:** control totals caught a divide-by-zero in an upstream model output before any pipeline code ran.

### 2026-12-16: A2 Bronze design decisions
- **Checkpoints:** own volume, `retailiq.landing.checkpoints`, one folder per table holding both the inferred schema and the processed-file log (`schemaLocation` = `checkpointLocation`, as the docs allow). A path under `/Volumes/` is catalog/schema/volume, so the plan's `landing/_checkpoints` would itself have been a volume; keeping state out of the `files` volume means a landing folder only ever holds data.
- **All-string Bronze:** no `cloudFiles.inferColumnTypes`. Bronze stays exactly as received; the dbt staging casts already do the typing. Consequence: the literal `inf` in stockout scores lands in Bronze as the string `inf`, and the cast in staging decides what it becomes (check in A3). `_rescued_data` then only catches structural mismatches, not bad values; bad values surface at the staging cast.
- **Lineage columns:** `_source_file` (from `_metadata.file_path`, since `input_file_name()` is unsupported on Unity Catalog) and `_ingested_at`. Staging selects `source_file` / `loaded_at`, so alias them there in A3 rather than bending Bronze to the old Snowflake names.
- **Table names:** last part of the landing folder (`ml/demand_forecasts` → `bronze.demand_forecasts`).
- **Write option:** `mergeSchema` on the stream write so the Delta table accepts columns Auto Loader adds after a drift restart.

### 2026-12-16: A2 first run, Bronze matches the source
- **What I did:** ran `01_bronze_autoloader` (Run all, serverless) twice.
- **What happened:** all eight Bronze tables equal the manifest row counts. First run 1 min 39 s; second run 32 s with every count unchanged (checkpoints skipped every file).
- **Open question from A1 answered:** the 1,360 infinite stockout scores are in `bronze.stockout_risk` as the string `'inf'`; `_rescued_data` is empty. Bronze has 80 STRING columns plus 8 TIMESTAMP (`_ingested_at`), as designed.
- **How I verified:** the notebook's manifest comparison; SQL on `bronze.stockout_risk` and `information_schema.columns`.
- **Interview angle:** a rerun costing 32 s and loading nothing is the cheapest proof of idempotent ingest.

### 2026-12-16: A2 tests, rerun, duplicate file, schema drift
- **Rerun:** `ingest("sales")` again → 421,570 before and after. The checkpoint skips files already processed; the Delta history shows no new write.
- **Same file under a new name:** copied `sales.csv` to `sales_copy.csv` → Bronze doubled to 843,140. Auto Loader tracks file names, not contents, so a re-delivered file is new data to it. Cleanup used `_source_file` to delete exactly those rows (Delta history: CREATE, STREAMING UPDATE, STREAMING UPDATE, DELETE). Where this should be caught in the pipeline: the A4 reconciliation (Bronze 843,140 vs manifest 421,570 → FAIL), and the duplicate keys would also break the `unique` tests in dbt staging.
- **Schema drift:** a `stores_v2.csv` with an extra `Region` column. First run stopped with `[UNKNOWN_FIELD_EXCEPTION.NEW_FIELDS_IN_FILE] Encountered unknown fields during parsing: [Region], which can be fixed by an automatic retry: true`. Auto Loader had already recorded the new schema, so the rerun loaded 90 rows: 45 from `stores_v2.csv` with Region, the original 45 with Region null. `mergeSchema` on the write let the Delta table take the column without a second failure. The notebook cell shows "Last execution failed" because one Spark query inside it failed, even though the test caught it. Cleanup: rows and file removed; `Region` stays as an empty nullable column (45 rows, 0 with Region).
- **Interview angle:** `addNewColumns` fails the stream once on purpose so the schema change is visible, then continues; in a scheduled job that means "retry on failure" is part of the design, not a workaround.

### 2026-12-16: A3, dbt runs on Databricks
- **Scope decision:** ported the models to Databricks only on this branch; `main` keeps the Snowflake version. Keeping one project for both targets would need target-specific branches for the renamed columns, and the Snowflake side could never be tested without paying for Snowflake compute.
- **How it went:** four `dbt build` runs. Errors in order: NUMBER (7 models), VARCHAR length (5), `try_to_timestamp_ntz` (3), then PASS=74. Then the value checks found two silent bugs that passed every dbt test: 32-bit FLOAT and `dayofweek` numbering (see the dialect table).
- **Deferred to A5:** `stg_sales_events`, `fact_realtime_sales`, `fact_realtime_demand_signal` and the `sales_events` source are disabled in `dbt_project.yml`; that data exists only in Snowflake. 13 of 16 models run now.
- **`inf` stockout scores:** `'inf'::double` becomes real infinity; 1,360 rows in `gold.fact_stockout_risk`, same as source. dbt tests don't flag it; the model output issue remains out of scope.
- **How I verified:** 74/74 dbt nodes pass (13 models + tests); Gold row counts equal the Snowflake MARTS counts recorded in Phase 0 (dim_date 182, dim_store 45, facts 421,570 / 424,901); measure sums equal `source_manifest.json` to the cent; holiday rows 29,661 = CSV.
- **Interview angle:** green dbt tests proved nothing about values; comparing totals to the source caught a precision bug worth 89 cents on one table, and a weekday shift on every row of another.

### 2026-12-16: A4, reconciliation as a control
- **What I built:** `02_reconcile` writes one PASS/FAIL row per check to `retailiq.ops.recon_results` (run_id, checked_at, layer, table_name, check_name, source_value, target_value, tolerance, status). Bronze vs `source_manifest.json`: row count, distinct keys, measure sum (finite values, tolerance 0.01), nulls after cast, infinities, min/max date: 54 checks. Gold vs source: row counts and sums for six tables, `fact_demand` rows = sales rows (the left join must not fan out), 135 store-year sales totals, forecast rows per horizon, and a SHA-256 hash per `fact_sales` key compared with Bronze through a FULL OUTER JOIN: 18 checks.
- **Baseline choice:** no Snowflake export (cost). `build_source_manifest.py` now also writes `baselines`: sales by store and year (135 groups, summing exactly to the source total) and forecast rows by horizon (0: 421,570; 7: 3,331), recomputed in pandas from the CSVs. That checks the dbt logic against an independent calculation rather than against Snowflake.
- **Result:** run `e4f1b9dd`: 72 of 72 PASS.
- **Testing the control:** `02b_reconcile_test` copies `gold.fact_sales`, deletes 10 rows (store 1, dept 1, first 10 weeks), adds 100 to one value (store 2, dept 1, 2010-02-05), and runs the full reconciliation on the copy through the `sales_table` widget. Exactly four FAILs: row_count 421,570 vs 421,560; sum 6,737,218,987.11 vs 6,736,895,667.55; store-year totals 133 of 135 match; row hashes 11 mismatched (10 missing in gold, 1 value differs), with the keys listed. Scratch table dropped afterwards.
- **Interview angle:** a check that has never failed proves nothing; this one was broken on purpose and caught all of it, down to the exact keys.

### 2026-12-16: A6, one Job defined as an Asset Bundle
- **What I built:** `databricks.yml` + `databricks/resources/retailiq_job.yml`. Job `retailiq_pipeline`: `bronze_ingest` (notebook 01) → `dbt_build` (dbt task, `dbt build` on the Serverless Starter Warehouse, catalog `retailiq`) → `reconcile` (notebook 02 with `fail_on_error = true`). Email to the workspace user on failure. Three sequential tasks, well under the Free Edition limit of 5 concurrent. No schedule: runs on demand, to stay inside the daily serverless quota.
- **Choices:** no host or token in the bundle; the CLI login supplies the workspace (`databricks bundle validate` found it). The warehouse is looked up by name, not hard-coded. The plan's separate "fail if any FAIL" task became the last cell of the reconcile notebook, behind a `fail_on_error` widget that defaults to false, so interactive runs and the control test still finish. dbt in the Job is pinned `dbt-databricks~=1.9.0`, closing the version gap found in Phase 0 check 0.6 (laptop 1.9.8 vs notebook 1.13.1). `.databricks/` (bundle state) is gitignored.
- **What happened:** `bundle validate` OK; `bundle deploy` uploaded 133 files and created the Job; `bundle run` → TERMINATED SUCCESS in about 4 minutes. dbt rebuilt `gold.fact_sales` during the run (Delta history: CREATE OR REPLACE TABLE AS SELECT at 16:43 local); the Job's reconciliation `bef8ca20` → 72 of 72 PASS.
- **Testing the gate:** ran the deployed reconcile notebook against a copy of `fact_sales` missing 10 rows with `fail_on_error = true` → task failed with `Exception: Reconciliation failed: 4 checks FAIL (run_id 7ff1fd50...)`. The failure email itself was not tested (one-off runs don't carry the Job's notification settings).
- **A5 skipped for now** (optional streaming); the three real-time models stay disabled.
- **Interview angle:** the pipeline is code: one `bundle deploy` recreates the Job from git, and a data-quality failure stops the run instead of leaving bad tables marked green.

### 2026-12-16: Silver fixed (after A6)
- **Problem:** Silver was five views that cast and renamed only. Duplicates in Bronze flowed straight to Gold, and the three ML marts read Bronze directly (carried over from Snowflake, where they read `ML` directly).
- **Change:** every staging model keeps one row per business key (`qualify row_number() ... order by _ingested_at desc, _source_file desc = 1`); new `stg_demand_forecasts`, `stg_sales_anomalies`, `stg_stockout_risk` hold the ML casts, and the ML marts became `select * except (source_file, loaded_at)` from them; staging and intermediate are tables, not views; a key uniqueness test on each of the 7 staging models. Weather still has no Silver model (nothing uses it). `dbt build`: PASS=83, ERROR=0. Gold ML tables keep the same columns.
- **Proof:** delivered `sales.csv` again as `sales_redelivered.csv`, ran the Job. Bronze 843,140; Silver and Gold 421,570, Gold total 6,737,218,987.11. Reconciliation `c6f76067`: exactly 2 FAILs, both Bronze (row_count, sum_Weekly_Sales); the Job failed with `Reconciliation failed: 2 checks FAIL`. Cleaned up (Bronze rows deleted by `_source_file`, file removed), reran: `2348c08c` 72 of 72 PASS.
- **Surprise:** the first attempt reused the name `sales_copy.csv` from the A2 test and Auto Loader skipped it. The checkpoint remembers every processed path, even after the file and its rows were deleted. A re-sent file needs a new name (or `cloudFiles.allowOverwrites`).
- **Lineage note:** when a key arrives twice, Gold's `source_file` shows the newest delivery, which is the one kept.

## Dialect differences (Snowflake -> Databricks)
| Model | Snowflake SQL | Problem on Databricks | Fix |
|---|---|---|---|
| all staging + ML marts | `::number` | `[UNSUPPORTED_DATATYPE] Unsupported data type "NUMBER"`. Databricks has no NUMBER; Snowflake's bare NUMBER is NUMBER(38,0), a whole number. | `::int` |
| fact_forecast, fact_anomalies, fact_stockout_risk, stg_inventory, stg_stores | `::varchar` | `[DATATYPE_MISSING_SIZE] DataType "VARCHAR" requires a length parameter`. Snowflake's bare VARCHAR is max length. | `::string` |
| fact_forecast, fact_anomalies, fact_stockout_risk | `try_to_timestamp_ntz(x::varchar)` | `[UNRESOLVED_ROUTINE] Cannot resolve routine try_to_timestamp_ntz`. | `try_cast(x as timestamp_ntz)`. All 1,692,942 values share one format (`2026-06-10T22:54:02+00:00`, always +00:00) and parse identically with `try_cast` and `try_to_timestamp`; `try_cast` keeps the NTZ type and null-on-bad-input. |
| all models with `::float` | `::float` | **Silent.** Built fine, but Spark FLOAT is 32-bit while Snowflake FLOAT is 64-bit. `fact_sales` summed to 6,737,218,986.22 vs source 6,737,218,987.11 (89 cents short); stockout sum also off. | `::double`. After the fix all five measure sums match the manifest to the cent. |
| dim_date | `dayofweek(date_day)` | **Silent.** Spark numbers Sunday = 1, Snowflake's default (WEEK_START = 0) Sunday = 0. Every date is a Friday: Databricks gave 6, Snowflake semantics give 5. Not checked against Snowflake directly (cost); based on Snowflake's documented default. | `dayofweek(date_day) - 1`, with a comment. `weekofyear` is ISO week in both; values 1 to 52. |
| stg_sales, stg_features, stg_stores | `is_holiday`, `store_type`, `source_file`, `loaded_at` | Snowflake's loader renamed `IsHoliday`, `Type` and added lineage columns at load time; Bronze keeps the CSV names. | Renamed in staging: `isholiday as is_holiday`, `type as store_type`, `_source_file as source_file`, `_ingested_at as loaded_at`. |
| schema.yml, dbt_project.yml | `database: RETAILIQ_DB`, schemas RAW/ML/STAGING/MARTS | Different catalog and layer names. | Sources → `retailiq.bronze`; staging/intermediate → `silver`, marts → `gold`. |

## Numbers
| Table | Source rows | Bronze rows | Silver/Gold rows | Recon status | Run time |
|---|---|---|---|---|---|
| sales | 421,570 | 421,570 | fact_sales 421,570 | Recon PASS (run e4f1b9dd) | |
| inventory | 421,570 | 421,570 | fact_inventory 421,570 | Recon PASS (run e4f1b9dd) | |
| features | 8,190 | 8,190 | stg_features (view) | Recon PASS (run e4f1b9dd), Bronze only | |
| weather | 8,190 | 8,190 | not used by dbt | Recon PASS (run e4f1b9dd), Bronze only | |
| stores | 45 | 45 | dim_store 45 | Recon PASS (run e4f1b9dd) | |
| ml/demand_forecasts | 424,901 | 424,901 | fact_forecast 424,901 | Recon PASS (run e4f1b9dd) | |
| ml/sales_anomalies | 421,570 | 421,570 | fact_anomalies 421,570 | Recon PASS (run e4f1b9dd) | |
| ml/stockout_risk | 421,570 | 421,570 | fact_stockout_risk 421,570 | Recon PASS (run e4f1b9dd) | |
