"""Recruiter-safe demo data for the public RetailIQ app.

The public Cloud Run deployment can run in demo mode to avoid Snowflake
warehouse usage and OpenAI API calls while keeping the dashboard experience
available for portfolio reviewers.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

from src.ml.stockout_risk import score_stockout_risk_frame
from src.utils.snowflake_queries import EXPECTED_PIPELINE_OBJECTS


DEMO_NOW_UTC = pd.Timestamp(datetime.now(timezone.utc)).floor("min")
DEMO_WEEK_START = pd.Timestamp("2026-06-19", tz="UTC")


def _demo_dates(periods: int = 12) -> pd.DatetimeIndex:
    return pd.date_range(end=DEMO_WEEK_START, periods=periods, freq="W-FRI")


def _limit(df: pd.DataFrame, limit: int | None = None) -> pd.DataFrame:
    if limit is None:
        return df.reset_index(drop=True)
    return df.head(int(limit)).reset_index(drop=True)


def _apply_forecast_filters(
    df: pd.DataFrame,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = None,
) -> pd.DataFrame:
    filtered = df.copy()
    if store_id is not None and "store_id" in filtered.columns:
        filtered = filtered[filtered["store_id"] == int(store_id)]
    if dept_id is not None and "dept_id" in filtered.columns:
        filtered = filtered[filtered["dept_id"] == int(dept_id)]
    if horizon_days is not None and "horizon_days" in filtered.columns:
        filtered = filtered[filtered["horizon_days"] == int(horizon_days)]
    return filtered.reset_index(drop=True)


def demo_store_sales() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"store_id": 7, "store_type": "A", "store_size": 196321, "total_sales": 4_850_000.0, "avg_weekly_sales": 101_042.0, "sales_records": 48},
            {"store_id": 24, "store_type": "A", "store_size": 203819, "total_sales": 4_275_000.0, "avg_weekly_sales": 89_063.0, "sales_records": 48},
            {"store_id": 31, "store_type": "A", "store_size": 203750, "total_sales": 3_980_000.0, "avg_weekly_sales": 82_917.0, "sales_records": 48},
            {"store_id": 3, "store_type": "B", "store_size": 37392, "total_sales": 2_160_000.0, "avg_weekly_sales": 45_000.0, "sales_records": 48},
            {"store_id": 32, "store_type": "A", "store_size": 203007, "total_sales": 3_420_000.0, "avg_weekly_sales": 71_250.0, "sales_records": 48},
            {"store_id": 40, "store_type": "A", "store_size": 155083, "total_sales": 3_110_000.0, "avg_weekly_sales": 64_792.0, "sales_records": 48},
        ]
    )


def demo_department_sales() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"dept_id": 13, "total_sales": 3_410_000.0, "avg_weekly_sales": 71_042.0, "sales_records": 48},
            {"dept_id": 20, "total_sales": 2_930_000.0, "avg_weekly_sales": 61_042.0, "sales_records": 48},
            {"dept_id": 49, "total_sales": 2_510_000.0, "avg_weekly_sales": 52_292.0, "sales_records": 48},
            {"dept_id": 67, "total_sales": 2_180_000.0, "avg_weekly_sales": 45_417.0, "sales_records": 48},
            {"dept_id": 85, "total_sales": 1_780_000.0, "avg_weekly_sales": 37_083.0, "sales_records": 48},
            {"dept_id": 97, "total_sales": 1_420_000.0, "avg_weekly_sales": 29_583.0, "sales_records": 48},
        ]
    )


def demo_sales_trend() -> pd.DataFrame:
    dates = _demo_dates()
    weekly_sales = [1_185_000, 1_230_000, 1_208_500, 1_286_000, 1_330_500, 1_382_000, 1_361_000, 1_415_000, 1_472_000, 1_534_000, 1_586_000, 1_642_500]
    return pd.DataFrame(
        {
            "sales_date": dates,
            "weekly_sales": weekly_sales,
            "store_count": [6] * len(dates),
            "dept_count": [18, 18, 19, 19, 20, 20, 20, 21, 21, 22, 22, 22],
        }
    )


def demo_forecast_results() -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    stores = [7, 24, 31, 3, 32, 40]
    depts = [13, 20, 49, 67]
    for date_index, forecast_date in enumerate(_demo_dates(10)):
        for store_index, store_id in enumerate(stores):
            dept_id = depts[(store_index + date_index) % len(depts)]
            actual = 28_000 + (store_index * 2_850) + (date_index * 1_150) + ((dept_id % 7) * 420)
            predicted = actual * (0.94 + ((store_index + date_index) % 5) * 0.025)
            lower = predicted * 0.86
            upper = predicted * 1.16
            rows.append(
                {
                    "store_id": store_id,
                    "dept_id": dept_id,
                    "forecast_date": forecast_date,
                    "horizon_days": 7,
                    "actual_demand": round(actual, 2),
                    "predicted_demand": round(predicted, 2),
                    "prediction_interval_lower": round(lower, 2),
                    "prediction_interval_upper": round(upper, 2),
                    "model_name": "retailiq_demo_xgb_baseline",
                    "model_version": "demo_v1",
                    "forecast_error": round(actual - predicted, 2),
                    "absolute_error": round(abs(actual - predicted), 2),
                }
            )
    return pd.DataFrame(rows)


def demo_forecast_filter_options() -> pd.DataFrame:
    return demo_forecast_results()[["store_id", "dept_id", "horizon_days"]].drop_duplicates().sort_values(
        ["store_id", "dept_id", "horizon_days"]
    )


def demo_forecast_metrics(store_id: int | None = None, dept_id: int | None = None, horizon_days: int | None = 7) -> pd.DataFrame:
    filtered = _apply_forecast_filters(demo_forecast_results(), store_id, dept_id, horizon_days)
    if filtered.empty:
        return pd.DataFrame()
    denominator = filtered["actual_demand"].abs().sum()
    wape = 0.0 if denominator == 0 else filtered["absolute_error"].sum() / denominator
    return pd.DataFrame(
        [
            {
                "predicted_demand": filtered["predicted_demand"].sum(),
                "actual_demand": filtered["actual_demand"].sum(),
                "wape": wape,
                "forecast_rows": len(filtered),
                "scored_rows": filtered["actual_demand"].notna().sum(),
                "start_date": filtered["forecast_date"].min(),
                "end_date": filtered["forecast_date"].max(),
            }
        ]
    )


def demo_forecast_trend(store_id: int | None = None, dept_id: int | None = None, horizon_days: int | None = 7) -> pd.DataFrame:
    filtered = _apply_forecast_filters(demo_forecast_results(), store_id, dept_id, horizon_days)
    if filtered.empty:
        return filtered
    grouped = (
        filtered.groupby("forecast_date", as_index=False)
        .agg(
            predicted_demand=("predicted_demand", "sum"),
            actual_demand=("actual_demand", "sum"),
            absolute_error=("absolute_error", "sum"),
            forecast_rows=("store_id", "size"),
        )
        .sort_values("forecast_date")
    )
    grouped["wape"] = grouped["absolute_error"] / grouped["actual_demand"].abs().replace(0, pd.NA)
    return grouped


def demo_forecast_detail(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 7,
    limit: int = 250,
) -> pd.DataFrame:
    filtered = _apply_forecast_filters(demo_forecast_results(), store_id, dept_id, horizon_days)
    return _limit(filtered.sort_values(["forecast_date", "absolute_error"], ascending=[False, False]), limit)


def demo_streaming_sales_metrics() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "event_count": 250,
                "streaming_sales": 31_790.0,
                "units_sold": 1_737,
                "active_stores": 33,
                "active_departments": 74,
                "first_event_time": DEMO_NOW_UTC - pd.Timedelta(minutes=28),
                "latest_event_time": DEMO_NOW_UTC,
                "source_object": "DEMO.FACT_REALTIME_SALES",
            }
        ]
    )


def demo_streaming_sales_trend() -> pd.DataFrame:
    minutes = pd.date_range(end=DEMO_NOW_UTC, periods=12, freq="min")
    events = [12, 16, 13, 19, 24, 21, 28, 26, 22, 18, 27, 24]
    sales = [round(event_count * (82 + (index % 4) * 9.5), 2) for index, event_count in enumerate(events)]
    units = [event_count * (4 + index % 3) for index, event_count in enumerate(events)]
    return pd.DataFrame({"event_minute": minutes, "events": events, "sales_amount": sales, "units_sold": units})


def demo_recent_sales_events(limit: int = 100) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    channels = ["store", "online", "pickup"]
    stores = [7, 3, 34, 31, 40, 24, 27, 32]
    depts = [13, 18, 67, 83, 97, 20, 95, 40, 49, 85]
    for index in range(80):
        store_id = stores[index % len(stores)]
        dept_id = depts[index % len(depts)]
        units = 2 + (index * 3) % 14
        sales_amount = round(units * (5.95 + ((index + store_id) % 9) * 4.4), 2)
        event_time = DEMO_NOW_UTC - pd.Timedelta(seconds=index * 18)
        rows.append(
            {
                "event_time": event_time,
                "store_id": store_id,
                "dept_id": dept_id,
                "sku": f"SKU-{store_id:03d}-{dept_id:03d}-{(index * 17) % 999:03d}",
                "units_sold": units,
                "sales_amount": sales_amount,
                "channel": channels[index % len(channels)],
                "event_source": "demo_kafka_sales_simulator",
                "ingested_at": event_time + pd.Timedelta(seconds=5),
            }
        )
    return _limit(pd.DataFrame(rows), limit)


def demo_realtime_demand_signal_metrics() -> pd.DataFrame:
    stream = demo_streaming_sales_metrics().iloc[0]
    return pd.DataFrame(
        [
            {
                "signal_rows": 42,
                "event_count": stream["event_count"],
                "units_sold": stream["units_sold"],
                "realtime_sales_amount": stream["streaming_sales"],
                "active_stores": stream["active_stores"],
                "active_departments": stream["active_departments"],
                "latest_event_time": stream["latest_event_time"],
            }
        ]
    )


def demo_forecast_adjustment_detail(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 7,
    limit: int = 250,
) -> pd.DataFrame:
    filtered = _apply_forecast_filters(demo_forecast_results(), store_id, dept_id, horizon_days).copy()
    if filtered.empty:
        return filtered
    filtered["realtime_sales_signal"] = (filtered["actual_demand"] * 0.08).round(2)
    filtered["live_adjustment"] = filtered[["realtime_sales_signal", "predicted_demand"]].apply(
        lambda row: min(row["realtime_sales_signal"], row["predicted_demand"] * 0.35), axis=1
    )
    filtered["baseline_predicted_demand"] = filtered["predicted_demand"]
    filtered["live_adjusted_demand"] = filtered["baseline_predicted_demand"] + filtered["live_adjustment"]
    filtered["event_count"] = 3 + (filtered.index % 9)
    filtered["signal_week"] = filtered["forecast_date"]
    filtered["latest_event_time"] = DEMO_NOW_UTC
    columns = [
        "forecast_date",
        "store_id",
        "dept_id",
        "horizon_days",
        "baseline_predicted_demand",
        "realtime_sales_signal",
        "live_adjustment",
        "live_adjusted_demand",
        "event_count",
        "signal_week",
        "latest_event_time",
        "model_version",
    ]
    return _limit(filtered[columns].sort_values("live_adjustment", ascending=False), limit)


def demo_forecast_adjustment_metrics(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 7,
) -> pd.DataFrame:
    detail = demo_forecast_adjustment_detail(store_id, dept_id, horizon_days)
    if detail.empty:
        return pd.DataFrame()
    return pd.DataFrame(
        [
            {
                "baseline_predicted_demand": detail["baseline_predicted_demand"].sum(),
                "live_adjustment": detail["live_adjustment"].sum(),
                "live_adjusted_demand": detail["live_adjusted_demand"].sum(),
                "realtime_sales_signal": detail["realtime_sales_signal"].sum(),
                "forecast_rows": len(detail),
                "signal_rows": int((detail["event_count"] > 0).sum()),
                "latest_signal_time": detail["latest_event_time"].max(),
            }
        ]
    )


def demo_forecast_adjustment_trend(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 7,
) -> pd.DataFrame:
    detail = demo_forecast_adjustment_detail(store_id, dept_id, horizon_days)
    if detail.empty:
        return pd.DataFrame()
    actual = demo_forecast_results()[["forecast_date", "store_id", "dept_id", "actual_demand"]]
    merged = detail.merge(actual, on=["forecast_date", "store_id", "dept_id"], how="left")
    return (
        merged.groupby("forecast_date", as_index=False)
        .agg(
            baseline_predicted_demand=("baseline_predicted_demand", "sum"),
            live_adjustment=("live_adjustment", "sum"),
            live_adjusted_demand=("live_adjusted_demand", "sum"),
            actual_demand=("actual_demand", "sum"),
            realtime_sales_signal=("realtime_sales_signal", "sum"),
            forecast_rows=("store_id", "size"),
            signal_rows=("event_count", "count"),
        )
        .sort_values("forecast_date")
    )


def demo_demand_detail() -> pd.DataFrame:
    base = demo_forecast_detail(limit=36).copy()
    demand = base.rename(columns={"forecast_date": "demand_date", "actual_demand": "observed_demand"}).drop(
        columns=["predicted_demand"],
        errors="ignore",
    )
    demand["available_inventory"] = (demand["observed_demand"] * (0.72 + (demand.index % 6) * 0.13)).round(0)
    demand["safety_stock_units"] = (demand["observed_demand"] * 0.18).round(0)
    demand["reorder_point_units"] = (demand["observed_demand"] * 0.62).round(0)
    scored = demand.rename(columns={"observed_demand": "predicted_demand"})
    scored = score_stockout_risk_frame(scored, "predicted_demand", "available_inventory")
    scored = scored.rename(columns={"predicted_demand": "observed_demand"})
    return scored[
        [
            "store_id",
            "dept_id",
            "demand_date",
            "observed_demand",
            "available_inventory",
            "safety_stock_units",
            "reorder_point_units",
            "stockout_risk_score",
            "risk_category",
            "recommended_action",
        ]
    ]


def demo_stockout_risk_results() -> pd.DataFrame:
    risk = demo_demand_detail().rename(columns={"demand_date": "risk_date", "observed_demand": "predicted_demand"})
    risk["model_version"] = "demo_v1"
    order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    risk["risk_sort"] = risk["risk_category"].map(order)
    return risk.sort_values(["risk_sort", "stockout_risk_score"], ascending=[True, False]).drop(columns=["risk_sort"])


def demo_anomaly_results() -> pd.DataFrame:
    trend = demo_sales_trend()
    rows: list[dict[str, Any]] = []
    for index, row in trend.iterrows():
        for store_id in [7, 24, 31, 3]:
            score = ((index % 5) - 2) * 0.86
            if index in {8, 10} and store_id in {7, 31}:
                score = 3.2 if store_id == 7 else -2.8
            severity = "High" if abs(score) >= 3 else "Medium" if abs(score) >= 2 else "Low"
            rows.append(
                {
                    "store_id": store_id,
                    "dept_id": [13, 20, 49, 67][index % 4],
                    "sales_date": row["sales_date"],
                    "weekly_sales": round(row["weekly_sales"] / 6 + store_id * 170, 2),
                    "anomaly_score": round(score, 2),
                    "is_anomaly": abs(score) >= 2,
                    "severity": severity,
                    "direction": "Sales spike" if score > 0 else "Sales drop",
                    "model_version": "demo_zscore_v1",
                }
            )
    return pd.DataFrame(rows).sort_values(["is_anomaly", "anomaly_score"], ascending=[False, False])


def demo_executive_metrics() -> pd.DataFrame:
    sales = demo_sales_trend()
    risk = demo_stockout_risk_results()
    return pd.DataFrame(
        [
            {
                "total_sales": sales["weekly_sales"].sum(),
                "sales_records": 420_212,
                "store_count": 45,
                "dept_count": 81,
                "start_date": pd.Timestamp("2010-02-05", tz="UTC"),
                "end_date": sales["sales_date"].max(),
                "high_or_critical_risk_count": int(risk["risk_category"].isin(["High", "Critical"]).sum()),
            }
        ]
    )


def demo_platform_summary() -> pd.DataFrame:
    created = DEMO_NOW_UTC - pd.Timedelta(days=28)
    row_counts = {
        ("RAW", "SALES"): 421_570,
        ("RAW", "STORES"): 45,
        ("RAW", "FEATURES"): 8_190,
        ("RAW", "INVENTORY"): 12_600,
        ("RAW", "WEATHER"): 8_190,
        ("RAW", "SALES_EVENTS"): 250,
        ("STAGING", "STG_SALES"): 421_570,
        ("STAGING", "STG_STORES"): 45,
        ("STAGING", "STG_FEATURES"): 8_190,
        ("STAGING", "STG_INVENTORY"): 12_600,
        ("STAGING", "STG_SALES_EVENTS"): 250,
        ("MARTS", "DIM_STORE"): 45,
        ("MARTS", "DIM_DATE"): 143,
        ("MARTS", "FACT_SALES"): 421_570,
        ("MARTS", "FACT_INVENTORY"): 12_600,
        ("MARTS", "FACT_DEMAND"): 12_600,
        ("MARTS", "FACT_REALTIME_SALES"): 250,
        ("MARTS", "FACT_REALTIME_DEMAND_SIGNAL"): 42,
        ("MARTS", "FACT_FORECAST"): 36_540,
        ("MARTS", "FACT_STOCKOUT_RISK"): 36_540,
        ("MARTS", "FACT_ANOMALIES"): 421_570,
        ("ML", "DEMAND_FORECASTS"): 36_540,
        ("ML", "STOCKOUT_RISK"): 36_540,
        ("ML", "SALES_ANOMALIES"): 421_570,
    }
    rows = []
    for schema, table, _stage, _description in EXPECTED_PIPELINE_OBJECTS:
        row_count = row_counts.get((schema, table), 0)
        rows.append(
            {
                "table_schema": schema,
                "table_name": table,
                "table_type": "VIEW" if schema == "STAGING" else "BASE TABLE",
                "row_count": row_count,
                "created": created,
                "last_altered": DEMO_NOW_UTC - pd.Timedelta(minutes=(len(rows) + 1) * 3),
            }
        )
    return pd.DataFrame(rows)


def demo_pipeline_health() -> pd.DataFrame:
    inventory = demo_platform_summary()
    rows = []
    for schema, table, stage, description in EXPECTED_PIPELINE_OBJECTS:
        match = inventory[(inventory["table_schema"] == schema) & (inventory["table_name"] == table)]
        row = match.iloc[0]
        rows.append(
            {
                "pipeline_stage": stage,
                "table_schema": schema,
                "table_name": table,
                "object_name": f"{schema}.{table}",
                "description": description,
                "object_type": row["table_type"],
                "row_count": row["row_count"],
                "created": row["created"],
                "last_altered": row["last_altered"],
                "status": "Ready",
            }
        )
    return pd.DataFrame(rows)


def demo_quality_checks() -> pd.DataFrame:
    objects = demo_platform_summary()
    return objects.assign(
        object_name=lambda df: df["table_schema"] + "." + df["table_name"],
        status=lambda df: df["row_count"].map(lambda value: "Pass" if int(value) > 0 else "Review"),
    )[["object_name", "table_type", "row_count", "status", "last_altered"]]


def demo_result_for_question(question: str, row_limit: int = 100) -> pd.DataFrame:
    normalized = question.lower()
    if "live" in normalized or "stream" in normalized or "kafka" in normalized or "real-time" in normalized or "realtime" in normalized:
        if "forecast" in normalized or "demand signal" in normalized or "demand" in normalized:
            return _limit(demo_forecast_adjustment_detail(limit=20), row_limit)
        return _limit(demo_streaming_sales_metrics(), row_limit)
    if "stockout" in normalized or "risk" in normalized:
        if "highest" in normalized or "top" in normalized or "critical" in normalized:
            return _limit(demo_stockout_risk_results(), min(row_limit, 10))
        risk = demo_stockout_risk_results()
        return (
            risk.groupby("risk_category", as_index=False)
            .agg(
                risk_rows=("risk_category", "size"),
                avg_risk_score=("stockout_risk_score", "mean"),
                max_risk_score=("stockout_risk_score", "max"),
            )
            .sort_values("max_risk_score", ascending=False)
        )
    if "anomal" in normalized:
        anomalies = demo_anomaly_results().query("is_anomaly == True")
        return anomalies.groupby(["severity", "direction"], as_index=False).agg(
            anomaly_rows=("is_anomaly", "size"),
            avg_abs_anomaly_score=("anomaly_score", lambda values: values.abs().mean()),
        )
    if "forecast" in normalized or "wape" in normalized or "error" in normalized:
        metrics = demo_forecast_metrics()
        metrics.insert(0, "model_version", "demo_v1")
        return metrics[["model_version", "forecast_rows", "predicted_demand", "actual_demand", "wape"]]
    if "store" in normalized and ("highest" in normalized or "top" in normalized or "best" in normalized):
        return _limit(demo_store_sales(), min(row_limit, 10))
    if "department" in normalized or "dept" in normalized:
        return _limit(demo_department_sales(), min(row_limit, 10))
    if "trend" in normalized or "weekly" in normalized or "over time" in normalized:
        return _limit(demo_sales_trend().sort_values("sales_date", ascending=False), min(row_limit, 20))
    return demo_executive_metrics()


def load_demo_data(loader_name: str, **kwargs: Any) -> pd.DataFrame:
    """Return a demo DataFrame matching a Snowflake loader by name."""
    dispatch = {
        "fetch_platform_summary": demo_platform_summary,
        "fetch_pipeline_health": demo_pipeline_health,
        "fetch_executive_metrics": demo_executive_metrics,
        "fetch_sales_trend": demo_sales_trend,
        "fetch_store_sales": demo_store_sales,
        "fetch_department_sales": demo_department_sales,
        "fetch_demand_detail": demo_demand_detail,
        "fetch_baseline_forecast": demo_forecast_results,
        "fetch_forecast_results": demo_forecast_results,
        "fetch_forecast_filter_options": demo_forecast_filter_options,
        "fetch_forecast_metrics": demo_forecast_metrics,
        "fetch_forecast_trend": demo_forecast_trend,
        "fetch_forecast_detail": demo_forecast_detail,
        "fetch_realtime_demand_signal_metrics": demo_realtime_demand_signal_metrics,
        "fetch_forecast_adjustment_metrics": demo_forecast_adjustment_metrics,
        "fetch_forecast_adjustment_trend": demo_forecast_adjustment_trend,
        "fetch_forecast_adjustment_detail": demo_forecast_adjustment_detail,
        "fetch_anomaly_candidates": demo_anomaly_results,
        "fetch_stockout_risk_results": demo_stockout_risk_results,
        "fetch_anomaly_results": demo_anomaly_results,
        "fetch_quality_checks": demo_quality_checks,
        "fetch_streaming_sales_metrics": demo_streaming_sales_metrics,
        "fetch_streaming_sales_trend": demo_streaming_sales_trend,
        "fetch_recent_sales_events": demo_recent_sales_events,
    }
    loader = dispatch.get(loader_name)
    if loader is None:
        return pd.DataFrame()
    return loader(**kwargs)
