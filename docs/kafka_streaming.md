# Kafka Streaming Runbook

RetailIQ includes an optional local Kafka layer for a real-time sales-event demo. It does not replace the Walmart batch pipeline or Airflow DAG. It adds a streaming path beside them:

```text
Sales event simulator -> Kafka topic -> Snowflake consumer -> RAW.SALES_EVENTS -> dbt FACT_REALTIME_SALES -> Streamlit
```

## What This Demonstrates

- Event-driven ingestion with a Kafka-compatible broker
- Producer and consumer services with explicit schemas and validation
- Snowflake as the governed landing zone for real-time events
- dbt promotion from raw event data into an analytics-ready mart
- Streamlit monitoring for event volume, sales amount, and latest event freshness

## Start Kafka Locally

From the project root:

```bash
docker compose --profile streaming up -d kafka kafka-ui
```

Kafka is exposed to your Mac at:

```text
localhost:9094
```

Kafka UI is available at:

```text
http://localhost:8082
```

## Create Snowflake Objects

Run the focused Kafka setup once so `RAW.SALES_EVENTS` exists and the pipeline role can load it:

```sql
-- Run in Snowsight
USE ROLE ACCOUNTADMIN;
```

Then paste and run `cloud/snowflake_kafka_setup.sql`.

If you prefer to copy only the essential SQL:

```sql
USE ROLE ACCOUNTADMIN;

CREATE TABLE IF NOT EXISTS RETAILIQ_DB.RAW.SALES_EVENTS (
  EVENT_ID VARCHAR,
  EVENT_TIME TIMESTAMP_NTZ,
  STORE NUMBER,
  DEPT NUMBER,
  SKU VARCHAR,
  UNITS_SOLD NUMBER,
  SALES_AMOUNT FLOAT,
  CHANNEL VARCHAR,
  EVENT_SOURCE VARCHAR,
  INGESTED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

GRANT CREATE TABLE ON SCHEMA RETAILIQ_DB.RAW TO ROLE RETAILIQ_PIPELINE_ROLE;
GRANT SELECT, INSERT, TRUNCATE ON TABLE RETAILIQ_DB.RAW.SALES_EVENTS TO ROLE RETAILIQ_PIPELINE_ROLE;
```

## Publish Sales Events

The producer uses `data/processed/walmart/sales.csv` when present and falls back to fully synthetic event values otherwise.

```bash
python -m src.streaming.sales_event_producer --events 250 --interval-seconds 0.02
```

## Load Events Into Snowflake

For local terminal runs with key-pair auth, `SNOWFLAKE_PRIVATE_KEY_FILE` must point to your Mac path:

```bash
SNOWFLAKE_PRIVATE_KEY_FILE=/Users/saipraneethkmg/Documents/Retail/retailiq-demand-intelligence/secrets/snowflake/retailiq_airflow_key.p8
```

The `/opt/airflow/...` private-key path is only for Docker/Airflow containers.

For a bounded local smoke test:

```bash
python -m src.streaming.snowflake_event_consumer --max-messages 250
```

If your Snowflake local connection still uses MFA:

```bash
python -m src.streaming.snowflake_event_consumer --max-messages 250 --prompt-passcode
```

## Build The Streaming Mart

```bash
cd dbt_retailiq
dbt run --select stg_sales_events fact_realtime_sales
dbt test --select stg_sales_events fact_realtime_sales
cd ..
```

## View In Streamlit

Open the **Live Sales Stream** page. It reads from `MARTS.FACT_REALTIME_SALES` when dbt has run, and falls back to `RAW.SALES_EVENTS` when the raw stream has data but the mart has not been built yet.

## Stop Kafka

```bash
docker compose --profile streaming down
```

To remove the Kafka local volume:

```bash
docker compose --profile streaming down -v
```
