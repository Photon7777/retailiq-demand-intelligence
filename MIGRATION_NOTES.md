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

## Dialect differences (Snowflake -> Databricks)
| Model | Snowflake SQL | Problem on Databricks | Fix |
|---|---|---|---|

## Numbers
| Table | Source rows | Bronze rows | Silver/Gold rows | Recon status | Run time |
|---|---|---|---|---|---|
