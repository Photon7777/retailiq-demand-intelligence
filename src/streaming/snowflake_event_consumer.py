"""Consume Kafka sales events and persist them to Snowflake RAW.SALES_EVENTS."""

from __future__ import annotations

import argparse
from dataclasses import replace
from getpass import getpass
import json
import logging
from pathlib import Path
import sys
from typing import Any

import pandas as pd
from snowflake.connector.errors import ProgrammingError
from snowflake.connector.pandas_tools import write_pandas

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from src.streaming.event_schema import DEFAULT_SALES_TOPIC, normalize_sales_event
from src.utils.config import get_config
from src.utils.snowflake_connection import snowflake_connection


logger = logging.getLogger(__name__)

SALES_EVENTS_TABLE_DDL = """
CREATE TABLE IF NOT EXISTS {database}.{schema}.SALES_EVENTS (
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
)
"""


def sales_events_table_exists(connection, database: str, schema: str) -> bool:
    """Return whether the streaming landing table already exists."""
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM {database}.INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = %s
              AND TABLE_NAME = 'SALES_EVENTS'
            """,
            (schema.upper(),),
        )
        return int(cursor.fetchone()[0]) > 0


def create_sales_events_table(connection, database: str, schema: str) -> None:
    """Ensure the target Snowflake streaming landing table exists."""
    with connection.cursor() as cursor:
        try:
            cursor.execute(SALES_EVENTS_TABLE_DDL.format(database=database, schema=schema))
        except ProgrammingError as exc:
            if "Insufficient privileges" in str(exc) and sales_events_table_exists(connection, database, schema):
                logger.info("%s.%s.SALES_EVENTS already exists; continuing without CREATE TABLE privilege.", database, schema)
                return
            raise RuntimeError(
                "Unable to create RAW.SALES_EVENTS. Run cloud/snowflake_setup.sql as ACCOUNTADMIN "
                "or grant CREATE TABLE on RETAILIQ_DB.RAW to RETAILIQ_PIPELINE_ROLE."
            ) from exc


def truncate_sales_events_table(connection, database: str, schema: str) -> None:
    """Clear the streaming landing table for repeatable smoke tests."""
    with connection.cursor() as cursor:
        cursor.execute(f"TRUNCATE TABLE {database}.{schema}.SALES_EVENTS")


def write_event_batch(connection, events: list[dict[str, Any]], database: str, schema: str) -> int:
    """Append a batch of normalized sales events to Snowflake."""
    if not events:
        return 0

    # Let Snowflake populate INGESTED_AT via the table default. Passing pandas
    # nanosecond timestamps through Parquet can produce invalid historical dates.
    df = pd.DataFrame(events)
    success, _num_chunks, num_rows, output = write_pandas(
        conn=connection,
        df=df,
        table_name="SALES_EVENTS",
        database=database,
        schema=schema,
        quote_identifiers=True,
        auto_create_table=False,
        overwrite=False,
    )
    if not success:
        raise RuntimeError(f"Snowflake event load failed: {output}")
    return int(num_rows)


def consume_sales_events(
    *,
    bootstrap_servers: str,
    topic: str,
    group_id: str,
    batch_size: int,
    max_messages: int | None,
    poll_timeout_seconds: float,
    snowflake_passcode: str | None = None,
    truncate_first: bool = False,
) -> int:
    """Consume Kafka events and write valid batches to Snowflake."""
    try:
        from confluent_kafka import Consumer
    except ImportError as exc:
        raise RuntimeError("confluent-kafka is required. Run `pip install -r requirements.txt`.") from exc

    config = get_config()
    if snowflake_passcode:
        config = replace(config, snowflake_passcode=snowflake_passcode)
    target_schema = config.snowflake_schema or "RAW"

    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
        }
    )
    consumer.subscribe([topic])

    consumed = 0
    loaded = 0
    batch: list[dict[str, Any]] = []

    try:
        with snowflake_connection(config) as connection:
            create_sales_events_table(connection, config.snowflake_database, target_schema)
            if truncate_first:
                truncate_sales_events_table(connection, config.snowflake_database, target_schema)

            while max_messages is None or consumed < max_messages:
                message = consumer.poll(poll_timeout_seconds)
                if message is None:
                    if max_messages is not None:
                        break
                    continue
                if message.error():
                    logger.warning("Kafka consumer error: %s", message.error())
                    continue

                try:
                    payload = json.loads(message.value().decode("utf-8"))
                    batch.append(normalize_sales_event(payload))
                    consumed += 1
                except (json.JSONDecodeError, ValueError, TypeError) as exc:
                    logger.warning("Skipping malformed sales event: %s", exc)
                    consumer.commit(message=message, asynchronous=False)
                    continue

                if len(batch) >= batch_size:
                    loaded += write_event_batch(connection, batch, config.snowflake_database, target_schema)
                    batch.clear()
                    consumer.commit(asynchronous=False)

            if batch:
                loaded += write_event_batch(connection, batch, config.snowflake_database, target_schema)
                consumer.commit(asynchronous=False)
    finally:
        consumer.close()

    logger.info("Consumed %s Kafka event(s); loaded %s row(s) into RAW.SALES_EVENTS", consumed, loaded)
    return loaded


def parse_args() -> argparse.Namespace:
    config = get_config()
    parser = argparse.ArgumentParser(description="Load Kafka sales events into Snowflake RAW.SALES_EVENTS.")
    parser.add_argument("--bootstrap-servers", default=config.kafka_bootstrap_servers)
    parser.add_argument("--topic", default=config.kafka_sales_topic or DEFAULT_SALES_TOPIC)
    parser.add_argument("--group-id", default=config.kafka_consumer_group)
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--max-messages", type=int, default=100)
    parser.add_argument("--poll-timeout-seconds", type=float, default=5)
    parser.add_argument("--snowflake-passcode")
    parser.add_argument("--prompt-passcode", action="store_true")
    parser.add_argument("--truncate-first", action="store_true")
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
    args = parse_args()
    passcode = args.snowflake_passcode
    if args.prompt_passcode:
        passcode = getpass("Snowflake MFA code: ")
    max_messages = None if args.max_messages <= 0 else args.max_messages
    consume_sales_events(
        bootstrap_servers=args.bootstrap_servers,
        topic=args.topic,
        group_id=args.group_id,
        batch_size=args.batch_size,
        max_messages=max_messages,
        poll_timeout_seconds=args.poll_timeout_seconds,
        snowflake_passcode=passcode,
        truncate_first=args.truncate_first,
    )


if __name__ == "__main__":
    main()
