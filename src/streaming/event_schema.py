"""Retail sales event schema helpers for Kafka streaming."""

from __future__ import annotations

from datetime import datetime, timezone
import random
from typing import Any
from uuid import uuid4


DEFAULT_SALES_TOPIC = "retailiq.sales.events"
SALES_EVENT_FIELDS = (
    "event_id",
    "event_time",
    "store",
    "dept",
    "sku",
    "units_sold",
    "sales_amount",
    "channel",
    "event_source",
)
VALID_CHANNELS = ("store", "pickup", "online")


def _utc_event_time() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def generate_sales_event(
    *,
    store: int | None = None,
    dept: int | None = None,
    weekly_sales: float | None = None,
    event_time: str | None = None,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Generate a realistic single-sale event for local Kafka demos."""
    rng = rng or random.Random()
    store_id = int(store if store is not None else rng.randint(1, 45))
    dept_id = int(dept if dept is not None else rng.randint(1, 99))
    units_sold = max(1, int(rng.triangular(1, 18, 4)))

    if weekly_sales is None:
        unit_price = round(rng.uniform(4.5, 95.0), 2)
    else:
        unit_price = round(max(float(weekly_sales), 1.0) / max(units_sold * rng.randint(70, 180), 1), 2)

    return {
        "event_id": str(uuid4()),
        "event_time": event_time or _utc_event_time(),
        "store": store_id,
        "dept": dept_id,
        "sku": f"SKU-{store_id:03d}-{dept_id:03d}-{rng.randint(1, 999):03d}",
        "units_sold": units_sold,
        "sales_amount": round(units_sold * unit_price, 2),
        "channel": rng.choice(VALID_CHANNELS),
        "event_source": "kafka_sales_simulator",
    }


def normalize_sales_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize event fields to Snowflake column-friendly values."""
    missing = [field for field in SALES_EVENT_FIELDS if field not in payload]
    if missing:
        raise ValueError(f"Sales event is missing required field(s): {', '.join(missing)}")

    normalized = {
        "EVENT_ID": str(payload["event_id"]),
        "EVENT_TIME": pd_timestamp_string(payload["event_time"]),
        "STORE": int(payload["store"]),
        "DEPT": int(payload["dept"]),
        "SKU": str(payload["sku"]),
        "UNITS_SOLD": int(payload["units_sold"]),
        "SALES_AMOUNT": float(payload["sales_amount"]),
        "CHANNEL": str(payload["channel"]).lower(),
        "EVENT_SOURCE": str(payload["event_source"]),
    }

    if normalized["UNITS_SOLD"] < 0:
        raise ValueError("Sales event units_sold cannot be negative")
    if normalized["SALES_AMOUNT"] < 0:
        raise ValueError("Sales event sales_amount cannot be negative")
    if normalized["CHANNEL"] not in VALID_CHANNELS:
        raise ValueError(f"Sales event channel must be one of: {', '.join(VALID_CHANNELS)}")
    return normalized


def validate_sales_event(payload: dict[str, Any]) -> bool:
    """Return True when a sales event can be normalized successfully."""
    normalize_sales_event(payload)
    return True


def pd_timestamp_string(value: Any) -> str:
    """Return a Snowflake-friendly timestamp string without pulling pandas into tests."""
    if isinstance(value, datetime):
        timestamp = value
    else:
        timestamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if timestamp.tzinfo is not None:
        timestamp = timestamp.astimezone(timezone.utc).replace(tzinfo=None)
    return timestamp.isoformat(sep=" ")

