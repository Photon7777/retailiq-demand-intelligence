from __future__ import annotations

import random

import pytest

from src.streaming.event_schema import generate_sales_event, normalize_sales_event, validate_sales_event
from src.streaming.snowflake_event_consumer import SALES_EVENTS_TABLE_DDL


def test_generate_sales_event_is_valid() -> None:
    event = generate_sales_event(store=4, dept=12, weekly_sales=12500, rng=random.Random(42))

    assert validate_sales_event(event)
    assert event["store"] == 4
    assert event["dept"] == 12
    assert event["sales_amount"] > 0


def test_normalize_sales_event_returns_snowflake_columns() -> None:
    event = generate_sales_event(store=1, dept=2, event_time="2026-06-10T12:00:00+00:00", rng=random.Random(7))
    normalized = normalize_sales_event(event)

    assert normalized["STORE"] == 1
    assert normalized["DEPT"] == 2
    assert normalized["EVENT_TIME"] == "2026-06-10 12:00:00"
    assert normalized["CHANNEL"] in {"store", "pickup", "online"}


def test_normalize_sales_event_rejects_missing_required_fields() -> None:
    event = generate_sales_event(rng=random.Random(3))
    event.pop("event_id")

    with pytest.raises(ValueError, match="event_id"):
        normalize_sales_event(event)


def test_sales_events_table_ddl_targets_raw_streaming_table() -> None:
    ddl = SALES_EVENTS_TABLE_DDL.upper()

    assert "SALES_EVENTS" in ddl
    assert "EVENT_ID" in ddl
    assert "EVENT_TIME" in ddl
    assert "SALES_AMOUNT" in ddl

