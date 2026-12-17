# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze tests (run cell by cell, once)
# MAGIC Proves restartability, shows the duplicate-file failure mode, and exercises schema drift.
# MAGIC Each test cleans up after itself so Bronze ends matching the manifest again.

# COMMAND ----------

# MAGIC %run ./01_bronze_autoloader

# COMMAND ----------

# MAGIC %md ## Test 1: rerun loads nothing new (checkpoint skips processed files)

# COMMAND ----------

before = spark.table("retailiq.bronze.sales").count()
after = ingest("sales", "sales")
print(f"before={before:,} after={after:,} ->", "PASS" if before == after else "FAIL")

# COMMAND ----------

# MAGIC %md ## Test 2: the same file under a new name gets loaded again

# COMMAND ----------

dbutils.fs.cp(f"{LANDING}/sales/sales.csv", f"{LANDING}/sales/sales_copy.csv")
print("after copy:", f"{ingest('sales', 'sales'):,}", "(expect 843,140: Auto Loader tracks file names, not contents)")
display(spark.sql("SELECT _source_file, count(*) AS rows FROM retailiq.bronze.sales GROUP BY 1"))

# COMMAND ----------

# Clean up: _source_file says exactly which rows came from the duplicate
spark.sql("DELETE FROM retailiq.bronze.sales WHERE _source_file LIKE '%/sales_copy.csv'")
dbutils.fs.rm(f"{LANDING}/sales/sales_copy.csv")
print("after cleanup:", f"{spark.table('retailiq.bronze.sales').count():,}", "(expect 421,570)")

# COMMAND ----------

# MAGIC %md ## Test 3: schema drift, a new column arrives

# COMMAND ----------

lines = open(f"{LANDING}/stores/stores.csv").read().splitlines()
with open(f"{LANDING}/stores/stores_v2.csv", "w") as f:
    f.write("\n".join([lines[0] + ",Region"] + [line + ",East" for line in lines[1:]]) + "\n")

try:
    ingest("stores", "stores")
    print("No failure (unexpected)")
except Exception as e:
    print("Expected failure on first run:", str(e)[:400])

print("rerun:", ingest("stores", "stores"), "rows (expect 90)")
display(spark.sql("SELECT _source_file, count(*) AS rows, count(Region) AS with_region FROM retailiq.bronze.stores GROUP BY 1"))

# COMMAND ----------

# Clean up: Region column stays (nullable, harmless); the extra rows and file go
spark.sql("DELETE FROM retailiq.bronze.stores WHERE _source_file LIKE '%/stores_v2.csv'")
dbutils.fs.rm(f"{LANDING}/stores/stores_v2.csv")
print("after cleanup:", spark.table("retailiq.bronze.stores").count(), "(expect 45)")
