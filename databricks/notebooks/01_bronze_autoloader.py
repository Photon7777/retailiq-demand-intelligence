# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze: Auto Loader ingest
# MAGIC Loads each landed CSV folder into `retailiq.bronze.<table>` exactly as received (all columns as strings),
# MAGIC plus `_source_file`, `_ingested_at` and `_rescued_data`. Files already recorded in a table's checkpoint are skipped,
# MAGIC so re-running is safe. Row counts are checked against `source_manifest.json` at the end.

# COMMAND ----------

import json

from pyspark.sql import functions as F

LANDING = "/Volumes/retailiq/landing/files"
CHECKPOINTS = "/Volumes/retailiq/landing/checkpoints"

# landing folder -> bronze table
SOURCES = {
    "stores": "stores",
    "sales": "sales",
    "features": "features",
    "inventory": "inventory",
    "weather": "weather",
    "ml/demand_forecasts": "demand_forecasts",
    "ml/sales_anomalies": "sales_anomalies",
    "ml/stockout_risk": "stockout_risk",
}

spark.sql("CREATE VOLUME IF NOT EXISTS retailiq.landing.checkpoints")

# COMMAND ----------


def ingest(source, table, fmt="csv"):
    """Load files in LANDING/<source>/ not yet seen into retailiq.bronze.<table>; return the table's row count."""
    state = f"{CHECKPOINTS}/{table}"  # holds both the inferred schema and the processed-file log
    stream = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", fmt)
        .option("cloudFiles.schemaLocation", state)
        .option("header", "true")
        .load(f"{LANDING}/{source}/")
        .withColumn("_source_file", F.col("_metadata.file_path"))
        .withColumn("_ingested_at", F.current_timestamp())
    )
    query = (
        stream.writeStream.option("checkpointLocation", state)
        .option("mergeSchema", "true")  # let the Delta table accept columns Auto Loader adds
        .trigger(availableNow=True)  # process what's waiting, then stop (required on serverless)
        .toTable(f"retailiq.bronze.{table}")
    )
    query.awaitTermination()
    return spark.table(f"retailiq.bronze.{table}").count()


# COMMAND ----------

manifest = json.load(open(f"{LANDING}/source_manifest.json"))["sources"]
results = []
for source, table in SOURCES.items():
    bronze, expected = ingest(source, table), manifest[source]["row_count"]
    results.append((table, bronze, expected, "OK" if bronze == expected else "MISMATCH"))
display(spark.createDataFrame(results, "table string, bronze_rows long, source_rows long, status string"))
