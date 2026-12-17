# Databricks notebook source
# MAGIC %md
# MAGIC # Control test: does reconciliation catch a broken table? (A4 step 5)
# MAGIC A check that never fails proves nothing. This copies `gold.fact_sales`, deletes 10 rows, changes one value,
# MAGIC and runs the full reconciliation against the copy. Expected FAILs: row_count, sum_weekly_sales,
# MAGIC store_year_totals_matching (133 of 135), row_hash_mismatches (11: 10 missing + 1 value differs).

# COMMAND ----------

SCRATCH = "retailiq.ops.scratch_fact_sales"
spark.sql(f"CREATE OR REPLACE TABLE {SCRATCH} AS SELECT * FROM retailiq.gold.fact_sales")

# break 1: drop the first 10 weeks of store 1, dept 1
deleted = spark.sql(f"DELETE FROM {SCRATCH} WHERE store_id = 1 AND dept_id = 1 AND sales_date <= '2010-04-09'").first()
# break 2: change one value
updated = spark.sql(f"UPDATE {SCRATCH} SET weekly_sales = weekly_sales + 100 WHERE store_id = 2 AND dept_id = 1 AND sales_date = '2010-02-05'").first()
print("deleted:", deleted[0], "| updated:", updated[0])

# COMMAND ----------

# MAGIC %run ./02_reconcile $sales_table="retailiq.ops.scratch_fact_sales"

# COMMAND ----------

spark.sql(f"DROP TABLE IF EXISTS {SCRATCH}")
dbutils.widgets.removeAll()
print("scratch table dropped")
