"""Publish simulated RetailIQ sales events into Kafka."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import random
import sys
import time
from typing import Iterable

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from src.streaming.event_schema import DEFAULT_SALES_TOPIC, generate_sales_event
from src.utils.config import get_config


logger = logging.getLogger(__name__)


def _load_seed_rows(source_file: Path) -> list[dict]:
    if not source_file.exists():
        logger.warning("Source file %s not found; using fully synthetic events", source_file)
        return []
    df = pd.read_csv(source_file)
    df.columns = [column.strip().lower() for column in df.columns]
    required = {"store", "dept"}
    if not required.issubset(df.columns):
        logger.warning("%s is missing store/dept columns; using fully synthetic events", source_file)
        return []
    if "weekly_sales" not in df.columns:
        df["weekly_sales"] = None
    return df[["store", "dept", "weekly_sales"]].dropna(subset=["store", "dept"]).to_dict("records")


def iter_sales_events(source_file: Path, event_count: int, seed: int | None = None) -> Iterable[dict]:
    """Yield generated sales events, optionally seeded from prepared Walmart sales rows."""
    rng = random.Random(seed)
    source_rows = _load_seed_rows(source_file)
    for _index in range(event_count):
        seed_row = rng.choice(source_rows) if source_rows else {}
        yield generate_sales_event(
            store=seed_row.get("store"),
            dept=seed_row.get("dept"),
            weekly_sales=seed_row.get("weekly_sales"),
            rng=rng,
        )


def publish_events(
    *,
    bootstrap_servers: str,
    topic: str,
    source_file: Path,
    event_count: int,
    interval_seconds: float,
    seed: int | None = None,
) -> int:
    """Publish generated events to Kafka and return the number queued."""
    try:
        from confluent_kafka import Producer
    except ImportError as exc:
        raise RuntimeError("confluent-kafka is required. Run `pip install -r requirements.txt`.") from exc

    producer = Producer({"bootstrap.servers": bootstrap_servers})
    delivered = 0

    def delivery_report(error, message) -> None:
        nonlocal delivered
        if error is not None:
            logger.error("Kafka delivery failed: %s", error)
            return
        delivered += 1
        logger.info("Delivered event to %s [%s] offset %s", message.topic(), message.partition(), message.offset())

    for event in iter_sales_events(source_file, event_count, seed=seed):
        producer.produce(
            topic,
            key=str(event["store"]),
            value=json.dumps(event).encode("utf-8"),
            callback=delivery_report,
        )
        producer.poll(0)
        if interval_seconds > 0:
            time.sleep(interval_seconds)

    producer.flush()
    return delivered


def publish_continuously(
    *,
    bootstrap_servers: str,
    topic: str,
    source_file: Path,
    event_count: int,
    interval_seconds: float,
    pause_seconds: float,
    seed: int | None = None,
) -> None:
    """Publish batches forever for local streaming demos."""
    batch_index = 0
    while True:
        batch_seed = None if seed is None else seed + batch_index
        delivered = publish_events(
            bootstrap_servers=bootstrap_servers,
            topic=topic,
            source_file=source_file,
            event_count=event_count,
            interval_seconds=interval_seconds,
            seed=batch_seed,
        )
        logger.info("Published automated batch %s with %s sales event(s)", batch_index + 1, delivered)
        batch_index += 1
        if pause_seconds > 0:
            time.sleep(pause_seconds)


def parse_args() -> argparse.Namespace:
    config = get_config()
    parser = argparse.ArgumentParser(description="Publish simulated RetailIQ sales events to Kafka.")
    parser.add_argument("--bootstrap-servers", default=config.kafka_bootstrap_servers)
    parser.add_argument("--topic", default=config.kafka_sales_topic or DEFAULT_SALES_TOPIC)
    parser.add_argument("--source-file", type=Path, default=Path("data/processed/walmart/sales.csv"))
    parser.add_argument("--events", type=int, default=100)
    parser.add_argument("--interval-seconds", type=float, default=0.05)
    parser.add_argument("--continuous", action="store_true", help="Keep publishing event batches until the process is stopped.")
    parser.add_argument("--pause-seconds", type=float, default=30.0, help="Sleep time between continuous batches.")
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
    args = parse_args()
    if args.continuous:
        publish_continuously(
            bootstrap_servers=args.bootstrap_servers,
            topic=args.topic,
            source_file=args.source_file,
            event_count=args.events,
            interval_seconds=args.interval_seconds,
            pause_seconds=args.pause_seconds,
            seed=args.seed,
        )
        return

    delivered = publish_events(
        bootstrap_servers=args.bootstrap_servers,
        topic=args.topic,
        source_file=args.source_file,
        event_count=args.events,
        interval_seconds=args.interval_seconds,
        seed=args.seed,
    )
    logger.info("Published %s sales event(s) to %s", delivered, args.topic)


if __name__ == "__main__":
    main()
