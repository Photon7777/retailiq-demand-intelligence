# Databricks notebook source
# MAGIC %md
# MAGIC # Reconciliation (A4)
# MAGIC Every check writes one row to `retailiq.ops.recon_results` with PASS or FAIL.
# MAGIC - **Bronze vs source:** row count, distinct keys, measure sum, nulls, infinities, min/max date, against `source_manifest.json`.
# MAGIC - **Gold vs source:** row counts, measure sums, sales by store and year, forecast rows by horizon.
# MAGIC - **Record level:** one SHA-256 hash per `fact_sales` key, Gold against Bronze; any mismatched keys are listed.
# MAGIC
# MAGIC The `sales_table` widget lets the control test point the Gold sales checks at a deliberately broken copy.

# COMMAND ----------

import json
import uuid
from datetime import datetime, timezone

dbutils.widgets.text("sales_table", "retailiq.gold.fact_sales")
dbutils.widgets.text("fail_on_error", "false")  # the Job sets "true" so any FAIL fails the run
SALES_TABLE = dbutils.widgets.get("sales_table")

LANDING = "/Volumes/retailiq/landing/files"
RUN_ID = str(uuid.uuid4())
CHECKED_AT = datetime.now(timezone.utc)
manifest = json.load(open(f"{LANDING}/source_manifest.json"))
results = []


def check(layer, table, name, source, target, tolerance=0.0):
    """Record one comparison; numbers pass within tolerance, anything else must be equal."""
    numeric = all(isinstance(v, (int, float)) for v in (source, target))
    ok = abs(source - target) <= tolerance if numeric else source == target
    results.append((RUN_ID, CHECKED_AT, layer, table, name, str(source), str(target), float(tolerance), "PASS" if ok else "FAIL"))


spark.sql("""
    CREATE TABLE IF NOT EXISTS retailiq.ops.recon_results (
        run_id STRING, checked_at TIMESTAMP, layer STRING, table_name STRING, check_name STRING,
        source_value STRING, target_value STRING, tolerance DOUBLE, status STRING)
""")

# COMMAND ----------

# MAGIC %md ## Bronze vs source manifest

# COMMAND ----------

for source, m in manifest["sources"].items():
    table = f"retailiq.bronze.{source.split('/')[-1]}"
    keys = ", ".join(f"`{k}`" for k in m["key_columns"])
    x = f"try_cast(`{m['measure']}` AS DOUBLE)"  # Bronze is all strings
    dates = f", min(`{m['date_column']}`) AS min_date, max(`{m['date_column']}`) AS max_date" if "date_column" in m else ""
    r = spark.sql(f"""
        SELECT count(*) AS row_count,
               count(DISTINCT {keys}) AS distinct_keys,
               sum({x}) FILTER (WHERE abs({x}) != double('inf')) AS measure_sum,
               count_if({x} IS NULL) AS measure_nulls,
               count_if(abs({x}) = double('inf')) AS measure_infinite
               {dates}
        FROM {table}
    """).first()
    check("bronze", table, "row_count", m["row_count"], r.row_count)
    check("bronze", table, "distinct_keys", m["distinct_keys"], r.distinct_keys)
    check("bronze", table, f"sum_{m['measure']}", m["measure_sum"], round(r.measure_sum or 0.0, 4), tolerance=0.01)
    check("bronze", table, "measure_nulls", m["measure_nulls"], r.measure_nulls)
    check("bronze", table, "measure_infinite", m["measure_infinite"], r.measure_infinite)
    if dates:
        check("bronze", table, "min_date", m["min_date"], r.min_date)
        check("bronze", table, "max_date", m["max_date"], r.max_date)

# COMMAND ----------

# MAGIC %md ## Gold vs source

# COMMAND ----------

# manifest source -> (gold table, measure column)
GOLD = {
    "sales": (SALES_TABLE, "weekly_sales"),
    "inventory": ("retailiq.gold.fact_inventory", "available_inventory"),
    "ml/demand_forecasts": ("retailiq.gold.fact_forecast", "predicted_demand"),
    "ml/sales_anomalies": ("retailiq.gold.fact_anomalies", "weekly_sales"),
    "ml/stockout_risk": ("retailiq.gold.fact_stockout_risk", "stockout_risk_score"),
    "stores": ("retailiq.gold.dim_store", "store_size"),
}
for source, (table, col) in GOLD.items():
    m = manifest["sources"][source]
    r = spark.sql(f"SELECT count(*) AS n, sum({col}) FILTER (WHERE abs({col}) != double('inf')) AS s FROM {table}").first()
    check("gold", table, "row_count", m["row_count"], r.n)
    check("gold", table, f"sum_{col}", m["measure_sum"], round(r.s or 0.0, 4), tolerance=0.01)

# fact_demand left-joins inventory onto sales: it must not gain or lose rows
check("gold", "retailiq.gold.fact_demand", "row_count_equals_sales",
      manifest["sources"]["sales"]["row_count"], spark.table("retailiq.gold.fact_demand").count())

baseline = manifest["baselines"]["sales_by_store_year"]
gold = {f"{r.store_id}|{r.year}": r.total for r in spark.sql(
    f"SELECT store_id, year(sales_date) AS year, round(sum(weekly_sales), 2) AS total FROM {SALES_TABLE} GROUP BY 1, 2").collect()}
check("gold", SALES_TABLE, "store_year_groups", len(baseline), len(gold))
check("gold", SALES_TABLE, "store_year_totals_matching", len(baseline),
      sum(1 for k, v in baseline.items() if k in gold and abs(gold[k] - v) <= 0.01))

for horizon, n in manifest["baselines"]["forecast_rows_by_horizon"].items():
    actual = spark.sql(f"SELECT count(*) AS n FROM retailiq.gold.fact_forecast WHERE horizon_days = {int(horizon)}").first().n
    check("gold", "retailiq.gold.fact_forecast", f"rows_horizon_{horizon}", n, actual)

# COMMAND ----------

# MAGIC %md ## Record level: one hash per fact_sales key, Gold vs Bronze

# COMMAND ----------

mismatches = spark.sql(f"""
    WITH src AS (
        SELECT cast(Store AS INT) AS store_id, cast(Dept AS INT) AS dept_id, cast(Date AS DATE) AS sales_date,
               sha2(concat_ws('|', cast(cast(Weekly_Sales AS DOUBLE) AS STRING), cast(cast(IsHoliday AS BOOLEAN) AS STRING)), 256) AS row_hash
        FROM retailiq.bronze.sales
    ),
    tgt AS (
        SELECT store_id, dept_id, sales_date, sha2(concat_ws('|', cast(weekly_sales AS STRING), cast(is_holiday AS STRING)), 256) AS row_hash
        FROM {SALES_TABLE}
    )
    SELECT coalesce(src.store_id, tgt.store_id) AS store_id,
           coalesce(src.dept_id, tgt.dept_id) AS dept_id,
           coalesce(src.sales_date, tgt.sales_date) AS sales_date,
           CASE WHEN tgt.row_hash IS NULL THEN 'missing in gold'
                WHEN src.row_hash IS NULL THEN 'extra in gold'
                ELSE 'value differs' END AS issue
    FROM src FULL OUTER JOIN tgt
      ON src.store_id = tgt.store_id AND src.dept_id = tgt.dept_id AND src.sales_date = tgt.sales_date
    WHERE src.row_hash IS DISTINCT FROM tgt.row_hash
""")
n_bad = mismatches.count()
check("gold", SALES_TABLE, "row_hash_mismatches", 0, n_bad)
if n_bad:
    display(mismatches.orderBy("store_id", "dept_id", "sales_date").limit(100))

# COMMAND ----------

# MAGIC %md ## Results

# COMMAND ----------

(spark.createDataFrame(results, "run_id string, checked_at timestamp, layer string, table_name string, check_name string, "
                                "source_value string, target_value string, tolerance double, status string")
 .write.mode("append").saveAsTable("retailiq.ops.recon_results"))

print(f"run_id = {RUN_ID}")
display(spark.sql(f"""
    SELECT layer, count(*) AS checks, count_if(status = 'PASS') AS passed, count_if(status = 'FAIL') AS failed
    FROM retailiq.ops.recon_results WHERE run_id = '{RUN_ID}' GROUP BY layer ORDER BY layer
"""))
display(spark.sql(f"SELECT * FROM retailiq.ops.recon_results WHERE run_id = '{RUN_ID}' AND status = 'FAIL'"))

# COMMAND ----------

failed = spark.sql(f"SELECT count(*) FROM retailiq.ops.recon_results WHERE run_id = '{RUN_ID}' AND status = 'FAIL'").first()[0]
if failed and dbutils.widgets.get("fail_on_error") == "true":
    raise Exception(f"Reconciliation failed: {failed} checks FAIL (run_id {RUN_ID}); see retailiq.ops.recon_results")
print(f"{failed} failed checks")
