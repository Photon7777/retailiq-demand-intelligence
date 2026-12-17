from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_kafka_streaming_assets_exist() -> None:
    required_paths = [
        "docs/kafka_streaming.md",
        "cloud/snowflake_kafka_setup.sql",
        "src/streaming/event_schema.py",
        "src/streaming/sales_event_producer.py",
        "src/streaming/snowflake_event_consumer.py",
        "dbt_retailiq/models/staging/stg_sales_events.sql",
        "dbt_retailiq/models/marts/fact_realtime_sales.sql",
        "dbt_retailiq/models/marts/fact_realtime_demand_signal.sql",
        "app/pages/8_Live_Sales_Stream.py",
    ]

    missing = [path for path in required_paths if not (PROJECT_ROOT / path).exists()]

    assert missing == []


def test_docker_compose_exposes_streaming_profile() -> None:
    compose_text = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "kafka:" in compose_text
    assert "kafka-ui:" in compose_text
    assert "kafka-producer:" in compose_text
    assert "kafka-consumer:" in compose_text
    assert "--continuous" in compose_text
    assert "--max-messages 0" in compose_text
    assert "- streaming" in compose_text
    assert "9094:9094" in compose_text
    assert "8082:8080" in compose_text


def test_streaming_env_placeholders_are_documented() -> None:
    env_text = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")

    assert "KAFKA_BOOTSTRAP_SERVERS=localhost:9094" in env_text
    assert "KAFKA_SALES_TOPIC=retailiq.sales.events" in env_text
    assert "KAFKA_CONSUMER_GROUP=retailiq-snowflake-loader" in env_text
    assert "KAFKA_AUTO_EVENTS=50" in env_text
    assert "SNOWFLAKE_DOCKER_PRIVATE_KEY_FILE=/app/secrets/snowflake/retailiq_airflow_key.p8" in env_text


def test_streaming_dbt_models_are_registered() -> None:
    schema_text = (PROJECT_ROOT / "dbt_retailiq/models/schema.yml").read_text(encoding="utf-8")

    assert "sales_events" in schema_text
    assert "stg_sales_events" in schema_text
    assert "fact_realtime_sales" in schema_text
    assert "fact_realtime_demand_signal" in schema_text
