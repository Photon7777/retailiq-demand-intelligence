# RetailIQ: Cloud-Native Retail Demand Intelligence Platform

[Live Demo](https://retailiq-demand-intelligence-420746557396.us-central1.run.app) | [Demo Script](docs/demo_script.md) | [Portfolio Walkthrough](docs/portfolio_walkthrough.md) | [Deployment Guide](cloud/cloud_run_deploy.md)

RetailIQ is a portfolio-grade retail analytics platform for demand forecasting, stockout risk monitoring, anomaly detection, and AI-assisted business analysis. The project is designed as an end-to-end cloud-native data product using Google Cloud Storage, Snowflake, dbt, Python, Streamlit, Docker, GitHub, and the OpenAI API.

This repository currently contains the Phase 3+ buildout: a professional project structure, Snowflake raw and ML-layer DDL, local and cloud ingestion utilities, dbt staging and mart models, full Walmart data preparation, synthetic inventory and weather generation, baseline forecasting, stockout risk scoring, anomaly detection, governed AI analyst workflows, optional Airflow orchestration, tests, Docker packaging, and a public Google Cloud Run deployment.

## Product Preview

![RetailIQ home dashboard](screenshots/retailiq_home.png)

| Executive overview | Demand forecasting |
| --- | --- |
| ![RetailIQ executive overview](screenshots/executive_overview.png) | ![RetailIQ demand forecasting](screenshots/demand_forecasting.png) |

## Portfolio Highlights

- **End-to-end data product**: raw Walmart data is prepared, loaded into Snowflake, transformed with dbt, scored with Python ML workflows, and served through Streamlit.
- **Airflow orchestration**: an optional DAG coordinates source validation, data prep, Snowflake loads, model training, ML output generation, and dbt runs.
- **Kafka streaming layer**: an optional local Kafka profile simulates live sales events, lands them in Snowflake, and promotes them through dbt.
- **Cloud deployment**: the public app runs on Google Cloud Run with Docker, Secret Manager, and Snowflake key-pair authentication.
- **Governed AI analyst**: OpenAI-generated analysis is constrained to approved Snowflake mart tables, read-only SQL, row limits, and visible query traceability.
- **Operational retail workflows**: dashboards cover executive KPIs, forecast accuracy, stockout exposure, anomaly investigation, and data quality.
- **Production-minded foundation**: tests, GitHub Actions CI, runbooks, cost controls, deployment docs, and credential hygiene are included from the start.

## Business Problem

Retail teams need reliable answers to recurring operational questions:

- Which stores and departments are underperforming?
- Where is demand likely to exceed inventory?
- Which sales movements are true anomalies versus normal seasonal variation?
- How accurate are forecasts by store, department, and time period?
- Can business users ask questions in plain English without waiting on ad hoc SQL?

RetailIQ is built to turn raw retail data into a Snowflake-backed intelligence layer that supports both dashboards and an AI Retail Analyst chatbot.

## Solution Architecture

The platform follows a layered analytics architecture:

1. **Data ingestion**: Walmart sales, stores, features, weather, and synthetic inventory files are staged locally and uploaded to Google Cloud Storage.
2. **Cloud warehouse**: Snowflake stores raw data in `RAW`, transformed tables in `STAGING` and `MARTS`, and model outputs in `ML` and `ANALYTICS`.
3. **Transformations**: dbt models clean, type, join, and document the analytics layer.
4. **Machine learning**: Python models generate demand forecasts, stockout risk scores, and anomaly flags.
5. **Application layer**: Streamlit provides executive KPIs, demand forecasts, inventory risk, anomaly investigation, data quality checks, and an AI analyst interface.
6. **AI analyst**: OpenAI-powered workflows translate business questions into governed Snowflake-backed answers with SQL guardrails.

For a deeper narrative, see [docs/architecture.md](docs/architecture.md) and [docs/portfolio_walkthrough.md](docs/portfolio_walkthrough.md).

## Tech Stack

- **Cloud storage**: Google Cloud Storage
- **Warehouse**: Snowflake
- **Transformations**: dbt with `dbt-snowflake`
- **Data and ML**: Python, pandas, NumPy, scikit-learn, XGBoost
- **Application**: Streamlit and Plotly
- **AI**: OpenAI API and LangChain
- **DevOps**: Docker, Docker Compose, Google Cloud Run, and GitHub
- **Orchestration**: Apache Airflow
- **Streaming**: Kafka-compatible local broker with producer and Snowflake consumer
- **Testing**: pytest

## Dataset

RetailIQ uses the Walmart Store Sales Forecasting dataset as its primary dataset. The expected files include:

- `sales.csv`: weekly sales by store and department
- `stores.csv`: store metadata such as type and size
- `features.csv`: external features such as temperature, fuel price, CPI, unemployment, markdowns, and holiday flags

The project also supports planned synthetic data generation for:

- `inventory.csv`: available inventory, safety stock, and reorder points
- `weather.csv`: optional weather enrichment for store-date analysis

Place Phase 1 sample files in `data/sample/` for smoke testing, or place the full Kaggle files in `data/raw/walmart/` for the Phase 2 workflow.

## Planned Features

- Local CSV ingestion into Snowflake raw tables
- GCS upload path for raw data staging
- dbt staging, intermediate, and mart models
- Demand forecasting by store, department, and date
- Stockout risk scoring using forecasted demand and available inventory
- Sales anomaly detection
- Data quality monitoring
- Streamlit executive dashboard
- AI Retail Analyst chatbot using Snowflake-backed SQL
- Airflow DAG for repeatable pipeline orchestration
- Dockerized local development and Cloud Run deployment

## Demo Walkthrough

Use [docs/demo_script.md](docs/demo_script.md) for a 4 to 6 minute walkthrough.

Recommended demo path:

1. Start on the live home page and explain the Snowflake-backed command center.
2. Open **Executive Overview** to show sales, store coverage, and risk KPIs.
3. Open **Demand Planner** to show forecast quality, filters, and model output marts.
4. Open **Inventory Risk** and **Sales Anomalies** to show operational model outputs.
5. Open **Pipeline Health** to show Snowflake object freshness, row counts, and pipeline readiness.
6. Open **AI Retail Analyst** and ask a governed business question.
7. Close with the repository structure, tests, and deployment guide.

## Quick Start

```bash
cd retailiq-demand-intelligence
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel pyproject-hooks
pip install -r requirements.txt
cp .env.example .env
```

Recommended local runtime: Python 3.11. If your Mac's default `python3` is Python 3.9, install Python 3.11 first and recreate the virtual environment.

```bash
brew install python@3.11
rm -rf .venv
python3.11 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install --upgrade pip setuptools wheel pyproject-hooks
pip install -r requirements.txt
```

Update `.env` with your Snowflake, GCP, and OpenAI configuration. Then create Snowflake objects:

If your Snowflake account requires multi-factor authentication, set:

```bash
SNOWFLAKE_AUTHENTICATOR=username_password_mfa
```

For authenticator-app codes, either type the current 6-digit code into the Streamlit sidebar before clicking **Check Snowflake Connection**, or temporarily set `SNOWFLAKE_PASSCODE` before a command-line connection test. Do not commit real passcodes or passwords.

```bash
snowsql -f cloud/snowflake_setup.sql
```

The repository includes a tiny sample dataset in `data/sample/` for smoke testing the pipeline:

```text
data/sample/sales.csv
data/sample/stores.csv
data/sample/features.csv
data/sample/inventory.csv
data/sample/weather.csv
```

For the full Walmart dataset, download the Walmart Store Sales Forecasting files and place them in `data/raw/walmart/`:

```text
data/raw/walmart/train.csv
data/raw/walmart/stores.csv
data/raw/walmart/features.csv
```

Then prepare canonical RetailIQ files, including synthetic inventory and weather:

```bash
python -m src.ingestion.prepare_walmart_data \
  --input-dir data/raw/walmart \
  --output-dir data/processed/walmart
```

Run the local-to-Snowflake ingestion:

```bash
python -m src.ingestion.load_to_snowflake --sample-dir data/sample --truncate-first
```

For the full prepared Walmart dataset, point the same loader at `data/processed/walmart`:

```bash
python -m src.ingestion.load_to_snowflake --sample-dir data/processed/walmart --truncate-first
```

If your Snowflake account requires MFA/TOTP:

```bash
python -m src.ingestion.load_to_snowflake --sample-dir data/sample --truncate-first --prompt-passcode
```

For dbt with Snowflake MFA, keep `SNOWFLAKE_AUTHENTICATOR=username_password_mfa`. If you are using a personal development Snowflake account, you can enable short-lived MFA token caching from a Snowsight worksheet:

```sql
ALTER ACCOUNT SET ALLOW_CLIENT_MFA_CACHING = TRUE;
```

Then run one Python connection check with a current passcode before running dbt:

```bash
export SNOWFLAKE_PASSCODE=123456
python -c "from src.utils.snowflake_connection import test_snowflake_connection; print(test_snowflake_connection())"
unset SNOWFLAKE_PASSCODE
```

Replace `123456` with the current 6-digit authenticator code.

Launch the Streamlit app:

```bash
streamlit run app/RetailIQ_Home.py
```

Run tests:

```bash
pytest
```

## Phase 2 Workflow

After the raw files and dbt marts are working, generate and publish ML outputs:

For a local-only Phase 2 run that prepares the Walmart files, trains the model, and writes ML output CSVs without touching Snowflake:

```bash
python -m src.pipelines.run_phase2 --local-only
```

To preview the full end-to-end command plan before running it:

```bash
python -m src.pipelines.run_phase2 --truncate-first --dry-run
```

To run the full local-to-Snowflake Phase 2 workflow after your Snowflake objects and MFA cache are ready:

```bash
python -m src.pipelines.run_phase2 --truncate-first
```

The individual commands remain available when you want to run one part at a time:

```bash
python -m src.ml.train_forecast_model --data-dir data/processed/walmart --model-dir models
python -m src.ml.generate_predictions \
  --data-dir data/processed/walmart \
  --model-path models/retailiq_forecast_model.pkl \
  --output-dir data/ml_outputs
```

Load the generated outputs into Snowflake. The loader creates the `ML` schema and output tables if they do not exist. With `--truncate-first`, it recreates those output tables so local reloads are repeatable:

```bash
python -m src.ingestion.load_ml_outputs_to_snowflake \
  --output-dir data/ml_outputs \
  --truncate-first \
  --prompt-passcode
```

Finally run dbt so `MARTS.FACT_FORECAST`, `MARTS.FACT_STOCKOUT_RISK`, and `MARTS.FACT_ANOMALIES` are available to Streamlit:

```bash
cd dbt_retailiq
dbt run
dbt test
cd ..
```

See [docs/phase2_runbook.md](docs/phase2_runbook.md) for granular setup, execution, validation, and troubleshooting steps.

## Docker Compose

For a simple containerized Streamlit run:

```bash
cp .env.example .env
docker compose up --build
```

The app will be available at `http://localhost:8501`.

## Airflow Orchestration

RetailIQ includes an optional Airflow DAG for local orchestration of the full data and ML pipeline.

```bash
export AIRFLOW_UID=$(id -u)
mkdir -p orchestration/airflow/logs orchestration/airflow/plugins
docker compose --profile airflow up --build airflow-init
docker compose --profile airflow up airflow-webserver airflow-scheduler
```

Open `http://localhost:8081`, sign in, and trigger `retailiq_phase2_pipeline`.

See [orchestration/airflow/README.md](orchestration/airflow/README.md) for configuration, Snowflake authentication notes, and shutdown commands.

## Kafka Streaming

RetailIQ includes an optional local Kafka layer for live sales-event demos.

```bash
docker compose --profile streaming up -d kafka kafka-ui
python -m src.streaming.sales_event_producer --events 250
python -m src.streaming.snowflake_event_consumer --max-messages 250
cd dbt_retailiq && dbt run --select stg_sales_events fact_realtime_sales && cd ..
```

Open `http://localhost:8082` for Kafka UI and open **Live Sales Stream** in Streamlit to inspect event health.

See [docs/kafka_streaming.md](docs/kafka_streaming.md) for the full runbook.

## Databricks Version

The warehouse layer also runs on a Databricks lakehouse (Free Edition, Unity Catalog): Auto Loader loads the source
files into Bronze, the same dbt project builds Silver and Gold, and a reconciliation step checks every table against the
source with 72 PASS/FAIL checks. The pipeline is one Databricks Job defined as an Asset Bundle in `databricks.yml`.

Moving dbt over surfaced five Snowflake-to-Databricks differences, two of which built without errors and returned wrong
values (32-bit FLOAT and weekday numbering); the reconciliation caught both.

See [docs/databricks_migration.md](docs/databricks_migration.md) for the architecture, how to run it, what broke, and the
reconciliation results. On this branch dbt targets Databricks; the Snowflake commands above apply to `main`.

## Deployment

RetailIQ is deployment-ready for Google Cloud Run using the included `Dockerfile`.

The recommended public deployment path is:

1. Create a read-only Snowflake app user with key-pair authentication.
2. Store the Snowflake private key in Google Secret Manager.
3. Deploy the Streamlit container to Cloud Run with `--min-instances 0` and a small max instance count.
4. Keep the local Walmart CSVs and generated model files out of the container image with `.dockerignore`.

See [cloud/cloud_run_deploy.md](cloud/cloud_run_deploy.md) for the full step-by-step deployment guide.

## Project Roadmap

### Phase 1: Foundation

- Repository structure and setup files
- Snowflake raw-layer DDL
- Environment and connection utilities
- Local CSV ingestion into Snowflake
- Baseline stockout risk scoring
- dbt project scaffold and starter tests
- Streamlit app shell and placeholder pages
- Architecture, data dictionary, KPI, methodology, and business docs

### Phase 1.5: Live Dashboard Bridge

- Query Snowflake marts from Streamlit
- Show live executive KPIs and table health
- Display a baseline demand forecast view
- Score stockout risk from observed demand and available inventory
- Surface simple anomaly and data quality views
- Add a rule-based AI analyst preview before OpenAI integration

### Phase 2: Data and Analytics Buildout

- Prepare the full Walmart dataset into canonical RetailIQ CSVs
- Generate synthetic inventory and weather records
- Train a baseline Random Forest forecasting model
- Generate forecast, stockout risk, and sales anomaly output files
- Persist model outputs to Snowflake `ML` tables
- Transform ML outputs into dbt marts for Streamlit dashboards
- Orchestrate the complete workflow with a repeatable Phase 2 runner

### Phase 3: Intelligence Layer

- Build governed AI Retail Analyst flow with safe SQL generation
- Execute read-only Snowflake `MARTS` queries with row limits
- Show answer, SQL rationale, generated SQL, and result preview in Streamlit
- Support deterministic analyst templates when `OPENAI_API_KEY` is not configured
- Add optional Airflow orchestration for the data and ML pipeline
- Add richer anomaly detection workflows
- Expand Streamlit dashboard interaction and drilldowns
- Add model evaluation and explainability
- Add richer deployment automation and CI/CD

### Phase 4: Streaming and Portfolio Polish

- Add local Kafka broker, producer, and Snowflake consumer
- Land live sales events in `RAW.SALES_EVENTS`
- Promote streaming events through dbt into `MARTS.FACT_REALTIME_SALES`
- Add Streamlit live sales stream monitoring

- Add screenshots and architecture diagrams
- Add sample business scenarios
- Add CI checks with GitHub Actions
- Publish a polished project walkthrough
