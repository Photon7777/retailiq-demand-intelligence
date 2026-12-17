# Kafka Streaming Runbook

RetailIQ includes an optional local Kafka layer for a real-time sales-event demo. It does not replace the Walmart batch pipeline or Airflow DAG. It adds a streaming path beside them:

```text
Sales event simulator -> Kafka topic -> Snowflake consumer -> RAW.SALES_EVENTS -> dbt FACT_REALTIME_SALES -> FACT_REALTIME_DEMAND_SIGNAL -> Streamlit
```

## What This Demonstrates

- Event-driven ingestion with a Kafka-compatible broker
- Producer and consumer services with explicit schemas and validation
- Snowflake as the governed landing zone for real-time events
- dbt promotion from raw event data into analytics-ready marts
- Streamlit monitoring for event volume, sales amount, latest event freshness, and forecast demand signals

## Start Kafka Locally

From the project root, start the broker, Kafka UI, automated producer, and automated Snowflake consumer:

```bash
docker compose --profile streaming up -d kafka kafka-ui kafka-producer kafka-consumer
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

## Publish Sales Events Manually

The producer uses `data/processed/walmart/sales.csv` when present and falls back to fully synthetic event values otherwise.

```bash
python -m src.streaming.sales_event_producer --events 250 --interval-seconds 0.02
```

For continuous local publishing outside Docker:

```bash
python -m src.streaming.sales_event_producer --continuous --events 50 --pause-seconds 30
```

## Load Events Into Snowflake Manually

For local terminal runs with key-pair auth, `SNOWFLAKE_PRIVATE_KEY_FILE` must point to your Mac path:

```bash
SNOWFLAKE_PRIVATE_KEY_FILE=/Users/saipraneethkmg/Documents/Retail/retailiq-demand-intelligence/secrets/snowflake/retailiq_airflow_key.p8
```

The `/opt/airflow/...` private-key path is only for Docker/Airflow containers.

For a bounded local smoke test:

```bash
python -m src.streaming.snowflake_event_consumer --max-messages 250
```

For a continuous local consumer outside Docker:

```bash
python -m src.streaming.snowflake_event_consumer --max-messages 0
```

If your Snowflake local connection still uses MFA:

```bash
python -m src.streaming.snowflake_event_consumer --max-messages 250 --prompt-passcode
```

## Build The Streaming Mart

```bash
cd dbt_retailiq
dbt run --select stg_sales_events fact_realtime_sales fact_realtime_demand_signal
dbt test --select stg_sales_events fact_realtime_sales fact_realtime_demand_signal
cd ..
```

## View In Streamlit

Open the **Live Sales Stream** page. It reads from `MARTS.FACT_REALTIME_SALES` when dbt has run, and falls back to `RAW.SALES_EVENTS` when the raw stream has data but the mart has not been built yet.

Open **Demand Planner** after building `MARTS.FACT_REALTIME_DEMAND_SIGNAL` to see baseline forecasts blended with the latest weekly store-department streaming signal.

## Stop Kafka

```bash
docker compose --profile streaming down
```

To remove the Kafka local volume:

```bash
docker compose --profile streaming down -v
```
