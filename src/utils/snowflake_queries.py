"""Reusable Snowflake query helpers for Streamlit pages."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from src.ml.anomaly_detection import flag_zscore_anomalies
from src.ml.stockout_risk import score_stockout_risk_frame
from src.utils.config import AppConfig, get_config
from src.utils.snowflake_connection import snowflake_connection


IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


EXPECTED_PIPELINE_OBJECTS: tuple[tuple[str, str, str, str], ...] = (
    ("RAW", "SALES", "Raw ingestion", "Weekly sales landing table"),
    ("RAW", "STORES", "Raw ingestion", "Store metadata landing table"),
    ("RAW", "FEATURES", "Raw ingestion", "Economic and holiday feature table"),
    ("RAW", "INVENTORY", "Raw ingestion", "Synthetic inventory landing table"),
    ("RAW", "WEATHER", "Raw ingestion", "Synthetic weather landing table"),
    ("RAW", "SALES_EVENTS", "Streaming ingestion", "Kafka sales event landing table"),
    ("STAGING", "STG_SALES", "dbt staging", "Typed sales staging view"),
    ("STAGING", "STG_STORES", "dbt staging", "Typed store staging view"),
    ("STAGING", "STG_FEATURES", "dbt staging", "Typed feature staging view"),
    ("STAGING", "STG_INVENTORY", "dbt staging", "Typed inventory staging view"),
    ("STAGING", "STG_SALES_EVENTS", "Streaming staging", "Typed Kafka sales event view"),
    ("MARTS", "DIM_STORE", "dbt marts", "Store dimension"),
    ("MARTS", "DIM_DATE", "dbt marts", "Calendar dimension"),
    ("MARTS", "FACT_SALES", "dbt marts", "Sales fact table"),
    ("MARTS", "FACT_INVENTORY", "dbt marts", "Inventory fact table"),
    ("MARTS", "FACT_DEMAND", "dbt marts", "Demand and inventory fact table"),
    ("MARTS", "FACT_REALTIME_SALES", "Streaming marts", "Real-time sales event fact table"),
    ("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", "Streaming marts", "Weekly demand signal from real-time sales events"),
    ("MARTS", "FACT_FORECAST", "Model marts", "Forecast fact table"),
    ("MARTS", "FACT_STOCKOUT_RISK", "Model marts", "Stockout risk fact table"),
    ("MARTS", "FACT_ANOMALIES", "Model marts", "Anomaly fact table"),
    ("ML", "DEMAND_FORECASTS", "ML outputs", "Forecast output table"),
    ("ML", "STOCKOUT_RISK", "ML outputs", "Stockout score output table"),
    ("ML", "SALES_ANOMALIES", "ML outputs", "Anomaly output table"),
)


def _identifier(value: str) -> str:
    """Validate and normalize a Snowflake identifier from config/code."""
    if not IDENTIFIER_PATTERN.match(value):
        raise ValueError(f"Unsafe Snowflake identifier: {value}")
    return value.upper()


def _database(config: AppConfig | None = None) -> str:
    config = config or get_config()
    return _identifier(config.snowflake_database or "RETAILIQ_DB")


def qualified_table(schema: str, table: str, config: AppConfig | None = None) -> str:
    """Return a fully qualified Snowflake table name."""
    return f"{_database(config)}.{_identifier(schema)}.{_identifier(table)}"


def object_exists(schema: str, table: str, config: AppConfig | None = None) -> bool:
    """Return whether a table or view exists in the configured Snowflake database."""
    database = _database(config)
    df = run_query(
        f"""
        select count(*) as object_count
        from {database}.information_schema.tables
        where table_schema = %(schema)s
          and table_name = %(table)s
        """,
        config=config,
        params={"schema": _identifier(schema), "table": _identifier(table)},
    )
    return bool(df.iloc[0]["object_count"]) if not df.empty else False


def run_query(sql: str, config: AppConfig | None = None, params: dict[str, Any] | None = None) -> pd.DataFrame:
    """Run a Snowflake query and return a DataFrame with lower-case columns."""
    with snowflake_connection(config) as connection:
        with connection.cursor() as cursor:
            cursor.execute(sql, params=params)
            df = cursor.fetch_pandas_all()
    df.columns = [column.lower() for column in df.columns]
    return df


def fetch_platform_summary(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch high-level source and mart table health."""
    database = _database(config)
    return run_query(
        f"""
        select
            table_schema,
            table_name,
            table_type,
            coalesce(row_count, 0) as row_count,
            created,
            last_altered
        from {database}.information_schema.tables
        where table_schema in ('RAW', 'STAGING', 'MARTS', 'ML')
        order by table_schema, table_name
        """,
        config=config,
    )


def fetch_pipeline_health(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch expected pipeline object status from Snowflake metadata."""
    database = _database(config)
    values_clause = ",\n            ".join(
        "('{schema}', '{table}', '{stage}', '{description}')".format(
            schema=schema,
            table=table,
            stage=stage.replace("'", "''"),
            description=description.replace("'", "''"),
        )
        for schema, table, stage, description in EXPECTED_PIPELINE_OBJECTS
    )
    return run_query(
        f"""
        with expected_objects as (
            select
                column1::varchar as table_schema,
                column2::varchar as table_name,
                column3::varchar as pipeline_stage,
                column4::varchar as description
            from values
            {values_clause}
        ),
        object_inventory as (
            select
                table_schema,
                table_name,
                table_type,
                coalesce(row_count, 0) as row_count,
                created,
                last_altered
            from {database}.information_schema.tables
            where table_schema in ('RAW', 'STAGING', 'MARTS', 'ML')
        )
        select
            e.pipeline_stage,
            e.table_schema,
            e.table_name,
            e.table_schema || '.' || e.table_name as object_name,
            e.description,
            coalesce(i.table_type, 'MISSING') as object_type,
            coalesce(i.row_count, 0) as row_count,
            i.created,
            i.last_altered,
            case
                when i.table_name is null then 'Missing'
                when i.table_type = 'BASE TABLE' and coalesce(i.row_count, 0) = 0 then 'Empty'
                else 'Ready'
            end as status
        from expected_objects as e
        left join object_inventory as i
            on e.table_schema = i.table_schema
            and e.table_name = i.table_name
        order by
            case e.pipeline_stage
                when 'Raw ingestion' then 1
                when 'dbt staging' then 2
                when 'dbt marts' then 3
                when 'Streaming ingestion' then 4
                when 'Streaming staging' then 5
                when 'Streaming marts' then 6
                when 'ML outputs' then 7
                when 'Model marts' then 8
                else 99
            end,
            e.table_schema,
            e.table_name
        """,
        config=config,
    )


def fetch_executive_metrics(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch core executive KPI metrics from mart tables."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    fact_demand = qualified_table("MARTS", "FACT_DEMAND", config)
    return run_query(
        f"""
        select
            coalesce(sum(s.weekly_sales), 0) as total_sales,
            count(*) as sales_records,
            count(distinct s.store_id) as store_count,
            count(distinct s.dept_id) as dept_count,
            min(s.sales_date) as start_date,
            max(s.sales_date) as end_date,
            count_if(d.available_inventory is not null and d.observed_demand / nullif(d.available_inventory, 0) > 0.90)
                as high_or_critical_risk_count
        from {fact_sales} as s
        left join {fact_demand} as d
            on s.store_id = d.store_id
            and s.dept_id = d.dept_id
            and s.sales_date = d.demand_date
        """,
        config=config,
    )


def fetch_sales_trend(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch weekly sales trend by date."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    return run_query(
        f"""
        select
            sales_date,
            sum(weekly_sales) as weekly_sales,
            count(distinct store_id) as store_count,
            count(distinct dept_id) as dept_count
        from {fact_sales}
        group by sales_date
        order by sales_date
        """,
        config=config,
    )


def fetch_store_sales(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch sales by store with store attributes."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    dim_store = qualified_table("MARTS", "DIM_STORE", config)
    return run_query(
        f"""
        select
            s.store_id,
            ds.store_type,
            ds.store_size,
            sum(s.weekly_sales) as total_sales,
            avg(s.weekly_sales) as avg_weekly_sales,
            count(*) as sales_records
        from {fact_sales} as s
        left join {dim_store} as ds
            on s.store_id = ds.store_id
        group by s.store_id, ds.store_type, ds.store_size
        order by total_sales desc
        """,
        config=config,
    )


def fetch_department_sales(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch sales by department."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    return run_query(
        f"""
        select
            dept_id,
            sum(weekly_sales) as total_sales,
            avg(weekly_sales) as avg_weekly_sales,
            count(*) as sales_records
        from {fact_sales}
        group by dept_id
        order by total_sales desc
        """,
        config=config,
    )


def fetch_demand_detail(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch demand and inventory detail, then score stockout risk."""
    fact_demand = qualified_table("MARTS", "FACT_DEMAND", config)
    df = run_query(
        f"""
        select
            store_id,
            dept_id,
            demand_date,
            observed_demand,
            available_inventory,
            safety_stock_units,
            reorder_point_units
        from {fact_demand}
        order by demand_date, store_id, dept_id
        """,
        config=config,
    )
    if df.empty:
        return df

    scored = df.rename(
        columns={
            "observed_demand": "predicted_demand",
            "available_inventory": "available_inventory",
        }
    )
    scored = score_stockout_risk_frame(scored, "predicted_demand", "available_inventory")
    return scored.rename(columns={"predicted_demand": "observed_demand"})


def fetch_baseline_forecast(config: AppConfig | None = None) -> pd.DataFrame:
    """Create a simple naive forecast view from observed sales for Phase 1.5."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    df = run_query(
        f"""
        select
            store_id,
            dept_id,
            sales_date,
            weekly_sales
        from {fact_sales}
        order by store_id, dept_id, sales_date
        """,
        config=config,
    )
    if df.empty:
        return df

    df["baseline_forecast"] = df.groupby(["store_id", "dept_id"])["weekly_sales"].shift(1)
    group_average = df.groupby(["store_id", "dept_id"])["weekly_sales"].transform("mean")
    df["baseline_forecast"] = df["baseline_forecast"].fillna(group_average)
    df["forecast_error"] = df["weekly_sales"] - df["baseline_forecast"]
    df["absolute_error"] = df["forecast_error"].abs()
    return df


def fetch_forecast_results(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch Phase 2 forecast results, falling back to the Phase 1.5 baseline."""
    if object_exists("MARTS", "FACT_FORECAST", config):
        fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
        return run_query(
            f"""
            select
                store_id,
                dept_id,
                forecast_date,
                horizon_days,
                predicted_demand,
                actual_demand,
                prediction_interval_lower,
                prediction_interval_upper,
                model_name,
                model_version,
                case
                    when actual_demand is null then null
                    else actual_demand - predicted_demand
                end as forecast_error,
                case
                    when actual_demand is null then null
                    else abs(actual_demand - predicted_demand)
                end as absolute_error
            from {fact_forecast}
            order by forecast_date, store_id, dept_id
            """,
            config=config,
        )

    baseline = fetch_baseline_forecast(config)
    if baseline.empty:
        return baseline

    return baseline.rename(
        columns={
            "sales_date": "forecast_date",
            "weekly_sales": "actual_demand",
            "baseline_forecast": "predicted_demand",
        }
    ).assign(
        horizon_days=0,
        prediction_interval_lower=lambda df: (df["predicted_demand"] * 0.85).clip(lower=0),
        prediction_interval_upper=lambda df: df["predicted_demand"] * 1.15,
        model_name="phase_1_5_naive_baseline",
        model_version="phase_1_5",
    )


def _forecast_where_clause(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build safe optional forecast filters for Snowflake queries."""
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if store_id is not None:
        conditions.append("store_id = %(store_id)s")
        params["store_id"] = int(store_id)
    if dept_id is not None:
        conditions.append("dept_id = %(dept_id)s")
        params["dept_id"] = int(dept_id)
    if horizon_days is not None:
        conditions.append("horizon_days = %(horizon_days)s")
        params["horizon_days"] = int(horizon_days)
    clause = f"where {' and '.join(conditions)}" if conditions else ""
    return clause, params


def _forecast_adjustment_where_clause(
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = None,
) -> tuple[str, dict[str, Any]]:
    """Build safe forecast filters for queries using a forecast table alias."""
    conditions: list[str] = []
    params: dict[str, Any] = {}
    if store_id is not None:
        conditions.append("f.store_id = %(store_id)s")
        params["store_id"] = int(store_id)
    if dept_id is not None:
        conditions.append("f.dept_id = %(dept_id)s")
        params["dept_id"] = int(dept_id)
    if horizon_days is not None:
        conditions.append("f.horizon_days = %(horizon_days)s")
        params["horizon_days"] = int(horizon_days)
    clause = f"where {' and '.join(conditions)}" if conditions else ""
    return clause, params


def _forecast_adjustment_cte(config: AppConfig | None = None, where_clause: str = "") -> str:
    """Return the Snowflake CTE used to blend forecasts with the realtime demand signal."""
    fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
    realtime_signal = qualified_table("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config)
    return f"""
        with forecast_base as (
            select
                f.store_id,
                f.dept_id,
                f.forecast_date,
                f.horizon_days,
                f.predicted_demand,
                f.actual_demand,
                f.model_version
            from {fact_forecast} as f
            {where_clause}
            qualify row_number() over (
                partition by f.store_id, f.dept_id, f.horizon_days
                order by f.forecast_date desc
            ) = 1
        ),
        latest_signal as (
            select
                store_id,
                dept_id,
                demand_week,
                event_count,
                units_sold,
                realtime_sales_amount,
                latest_event_time
            from {realtime_signal}
            qualify row_number() over (
                partition by store_id, dept_id
                order by demand_week desc, latest_event_time desc
            ) = 1
        ),
        adjusted as (
            select
                f.store_id,
                f.dept_id,
                f.forecast_date,
                f.horizon_days,
                f.predicted_demand as baseline_predicted_demand,
                f.actual_demand,
                f.model_version,
                s.demand_week as signal_week,
                coalesce(s.event_count, 0) as event_count,
                coalesce(s.units_sold, 0) as units_sold,
                coalesce(s.realtime_sales_amount, 0) as realtime_sales_signal,
                s.latest_event_time,
                least(
                    coalesce(s.realtime_sales_amount, 0),
                    greatest(coalesce(f.predicted_demand, 0) * 0.35, 0)
                ) as live_adjustment,
                coalesce(f.predicted_demand, 0)
                    + least(
                        coalesce(s.realtime_sales_amount, 0),
                        greatest(coalesce(f.predicted_demand, 0) * 0.35, 0)
                    ) as live_adjusted_demand
            from forecast_base as f
            left join latest_signal as s
                on f.store_id = s.store_id
                and f.dept_id = s.dept_id
        )
    """


def fetch_forecast_filter_options(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch compact filter options for the forecasting page."""
    if object_exists("MARTS", "FACT_FORECAST", config):
        fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
        return run_query(
            f"""
            select distinct
                store_id,
                dept_id,
                horizon_days
            from {fact_forecast}
            order by store_id, dept_id, horizon_days
            """,
            config=config,
        )

    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    return run_query(
        f"""
        select distinct
            store_id,
            dept_id,
            0 as horizon_days
        from {fact_sales}
        order by store_id, dept_id
        """,
        config=config,
    )


def fetch_forecast_metrics(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
) -> pd.DataFrame:
    """Fetch summary forecast metrics using Snowflake-side aggregation."""
    if not object_exists("MARTS", "FACT_FORECAST", config):
        baseline = fetch_baseline_forecast(config)
        if baseline.empty:
            return baseline
        filtered = baseline.copy()
        if store_id is not None:
            filtered = filtered[filtered["store_id"] == store_id]
        if dept_id is not None:
            filtered = filtered[filtered["dept_id"] == dept_id]
        denominator = filtered["weekly_sales"].abs().sum()
        wape = 0 if denominator == 0 else filtered["absolute_error"].sum() / denominator
        return pd.DataFrame(
            [
                {
                    "predicted_demand": filtered["baseline_forecast"].sum(),
                    "actual_demand": filtered["weekly_sales"].sum(),
                    "wape": wape,
                    "forecast_rows": len(filtered),
                    "scored_rows": len(filtered),
                    "start_date": filtered["sales_date"].min(),
                    "end_date": filtered["sales_date"].max(),
                }
            ]
        )

    fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
    where_clause, params = _forecast_where_clause(store_id, dept_id, horizon_days)
    return run_query(
        f"""
        select
            coalesce(sum(predicted_demand), 0) as predicted_demand,
            coalesce(sum(actual_demand), 0) as actual_demand,
            sum(abs(actual_demand - predicted_demand)) / nullif(sum(abs(actual_demand)), 0) as wape,
            count(*) as forecast_rows,
            count_if(actual_demand is not null) as scored_rows,
            min(forecast_date) as start_date,
            max(forecast_date) as end_date
        from {fact_forecast}
        {where_clause}
        """,
        config=config,
        params=params,
    )


def fetch_forecast_trend(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
) -> pd.DataFrame:
    """Fetch weekly aggregated forecast trend for responsive plotting."""
    if not object_exists("MARTS", "FACT_FORECAST", config):
        baseline = fetch_baseline_forecast(config)
        if baseline.empty:
            return baseline
        filtered = baseline.copy()
        if store_id is not None:
            filtered = filtered[filtered["store_id"] == store_id]
        if dept_id is not None:
            filtered = filtered[filtered["dept_id"] == dept_id]
        grouped = (
            filtered.groupby("sales_date", as_index=False)
            .agg(actual_demand=("weekly_sales", "sum"), predicted_demand=("baseline_forecast", "sum"), forecast_rows=("store_id", "size"))
            .rename(columns={"sales_date": "forecast_date"})
        )
        grouped["absolute_error"] = (grouped["actual_demand"] - grouped["predicted_demand"]).abs()
        grouped["wape"] = grouped["absolute_error"] / grouped["actual_demand"].abs().replace(0, pd.NA)
        return grouped

    fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
    where_clause, params = _forecast_where_clause(store_id, dept_id, horizon_days)
    return run_query(
        f"""
        select
            forecast_date,
            sum(predicted_demand) as predicted_demand,
            sum(actual_demand) as actual_demand,
            sum(abs(actual_demand - predicted_demand)) / nullif(sum(abs(actual_demand)), 0) as wape,
            count(*) as forecast_rows
        from {fact_forecast}
        {where_clause}
        group by forecast_date
        order by forecast_date
        """,
        config=config,
        params=params,
    )


def fetch_forecast_detail(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
    limit: int = 250,
) -> pd.DataFrame:
    """Fetch a capped detail table for the forecasting page."""
    if not object_exists("MARTS", "FACT_FORECAST", config):
        baseline = fetch_baseline_forecast(config)
        if baseline.empty:
            return baseline
        filtered = baseline.copy()
        if store_id is not None:
            filtered = filtered[filtered["store_id"] == store_id]
        if dept_id is not None:
            filtered = filtered[filtered["dept_id"] == dept_id]
        filtered = filtered.rename(
            columns={
                "sales_date": "forecast_date",
                "weekly_sales": "actual_demand",
                "baseline_forecast": "predicted_demand",
            }
        )
        filtered["horizon_days"] = 0
        filtered["model_version"] = "phase_1_5"
        return filtered.sort_values("absolute_error", ascending=False).head(limit)

    fact_forecast = qualified_table("MARTS", "FACT_FORECAST", config)
    where_clause, params = _forecast_where_clause(store_id, dept_id, horizon_days)
    params["limit"] = int(limit)
    return run_query(
        f"""
        select
            forecast_date,
            store_id,
            dept_id,
            horizon_days,
            actual_demand,
            predicted_demand,
            prediction_interval_lower,
            prediction_interval_upper,
            case
                when actual_demand is null then null
                else actual_demand - predicted_demand
            end as forecast_error,
            case
                when actual_demand is null then null
                else abs(actual_demand - predicted_demand)
            end as absolute_error,
            model_version
        from {fact_forecast}
        {where_clause}
        order by forecast_date desc, absolute_error desc nulls last, store_id, dept_id
        limit %(limit)s
        """,
        config=config,
        params=params,
    )


def fetch_realtime_demand_signal_metrics(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch weekly realtime demand signal coverage from the streaming mart."""
    if not object_exists("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config):
        return pd.DataFrame(
            [
                {
                    "signal_rows": 0,
                    "event_count": 0,
                    "units_sold": 0,
                    "realtime_sales_amount": 0.0,
                    "active_stores": 0,
                    "active_departments": 0,
                    "latest_event_time": pd.NaT,
                }
            ]
        )

    realtime_signal = qualified_table("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config)
    return run_query(
        f"""
        select
            count(*) as signal_rows,
            coalesce(sum(event_count), 0) as event_count,
            coalesce(sum(units_sold), 0) as units_sold,
            coalesce(sum(realtime_sales_amount), 0) as realtime_sales_amount,
            count(distinct store_id) as active_stores,
            count(distinct dept_id) as active_departments,
            max(latest_event_time) as latest_event_time
        from {realtime_signal}
        """,
        config=config,
    )


def fetch_forecast_adjustment_metrics(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
) -> pd.DataFrame:
    """Fetch baseline-vs-live-adjusted forecast summary metrics."""
    if not object_exists("MARTS", "FACT_FORECAST", config) or not object_exists("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config):
        return pd.DataFrame()

    where_clause, params = _forecast_adjustment_where_clause(store_id, dept_id, horizon_days)
    adjustment_cte = _forecast_adjustment_cte(config, where_clause)
    return run_query(
        f"""
        {adjustment_cte}
        select
            coalesce(sum(baseline_predicted_demand), 0) as baseline_predicted_demand,
            coalesce(sum(live_adjustment), 0) as live_adjustment,
            coalesce(sum(live_adjusted_demand), 0) as live_adjusted_demand,
            coalesce(sum(realtime_sales_signal), 0) as realtime_sales_signal,
            count(*) as forecast_rows,
            count_if(event_count > 0) as signal_rows,
            max(latest_event_time) as latest_signal_time
        from adjusted
        """,
        config=config,
        params=params,
    )


def fetch_forecast_adjustment_trend(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
) -> pd.DataFrame:
    """Fetch trend data comparing baseline forecast to live-adjusted forecast."""
    if not object_exists("MARTS", "FACT_FORECAST", config) or not object_exists("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config):
        return pd.DataFrame()

    where_clause, params = _forecast_adjustment_where_clause(store_id, dept_id, horizon_days)
    adjustment_cte = _forecast_adjustment_cte(config, where_clause)
    return run_query(
        f"""
        {adjustment_cte}
        select
            forecast_date,
            sum(baseline_predicted_demand) as baseline_predicted_demand,
            sum(live_adjustment) as live_adjustment,
            sum(live_adjusted_demand) as live_adjusted_demand,
            sum(actual_demand) as actual_demand,
            sum(realtime_sales_signal) as realtime_sales_signal,
            count(*) as forecast_rows,
            count_if(event_count > 0) as signal_rows
        from adjusted
        group by forecast_date
        order by forecast_date
        """,
        config=config,
        params=params,
    )


def fetch_forecast_adjustment_detail(
    config: AppConfig | None = None,
    store_id: int | None = None,
    dept_id: int | None = None,
    horizon_days: int | None = 0,
    limit: int = 250,
) -> pd.DataFrame:
    """Fetch store-department rows where realtime signals affect the forecast."""
    if not object_exists("MARTS", "FACT_FORECAST", config) or not object_exists("MARTS", "FACT_REALTIME_DEMAND_SIGNAL", config):
        return pd.DataFrame()

    where_clause, params = _forecast_adjustment_where_clause(store_id, dept_id, horizon_days)
    params["limit"] = int(limit)
    adjustment_cte = _forecast_adjustment_cte(config, where_clause)
    return run_query(
        f"""
        {adjustment_cte}
        select
            forecast_date,
            store_id,
            dept_id,
            horizon_days,
            baseline_predicted_demand,
            realtime_sales_signal,
            live_adjustment,
            live_adjusted_demand,
            event_count,
            signal_week,
            latest_event_time,
            model_version
        from adjusted
        order by live_adjustment desc, realtime_sales_signal desc, store_id, dept_id
        limit %(limit)s
        """,
        config=config,
        params=params,
    )


def fetch_anomaly_candidates(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch sales rows and apply a simple z-score anomaly screen."""
    fact_sales = qualified_table("MARTS", "FACT_SALES", config)
    df = run_query(
        f"""
        select
            store_id,
            dept_id,
            sales_date,
            weekly_sales
        from {fact_sales}
        order by sales_date, store_id, dept_id
        """,
        config=config,
    )
    if df.empty:
        return df
    flagged = flag_zscore_anomalies(df, "weekly_sales", threshold=2.0)
    flagged["severity"] = flagged["anomaly_score"].abs().map(
        lambda score: "High" if score >= 3 else "Medium" if score >= 2 else "Low"
    )
    flagged["direction"] = flagged["anomaly_score"].map(lambda score: "Sales spike" if score > 0 else "Sales drop")
    return flagged.sort_values(["is_anomaly", "anomaly_score"], ascending=[False, False])


def fetch_stockout_risk_results(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch Phase 2 stockout risk output, falling back to observed-demand scoring."""
    if object_exists("MARTS", "FACT_STOCKOUT_RISK", config):
        fact_stockout = qualified_table("MARTS", "FACT_STOCKOUT_RISK", config)
        return run_query(
            f"""
            select
                store_id,
                dept_id,
                risk_date,
                predicted_demand,
                available_inventory,
                stockout_risk_score,
                risk_category,
                recommended_action,
                model_version
            from {fact_stockout}
            order by
                case risk_category
                    when 'Critical' then 1
                    when 'High' then 2
                    when 'Medium' then 3
                    else 4
                end,
                stockout_risk_score desc
            """,
            config=config,
        )

    demand = fetch_demand_detail(config)
    if demand.empty:
        return demand
    return demand.rename(
        columns={
            "demand_date": "risk_date",
            "observed_demand": "predicted_demand",
        }
    ).assign(model_version="observed_demand_proxy")


def fetch_anomaly_results(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch Phase 2 anomaly output, falling back to the Phase 1.5 z-score screen."""
    if object_exists("MARTS", "FACT_ANOMALIES", config):
        fact_anomalies = qualified_table("MARTS", "FACT_ANOMALIES", config)
        return run_query(
            f"""
            select
                store_id,
                dept_id,
                sales_date,
                weekly_sales,
                anomaly_score,
                is_anomaly,
                severity,
                direction,
                model_version
            from {fact_anomalies}
            order by is_anomaly desc, abs(anomaly_score) desc, sales_date
            """,
            config=config,
        )

    return fetch_anomaly_candidates(config)


def fetch_quality_checks(config: AppConfig | None = None) -> pd.DataFrame:
    """Create a lightweight data quality status table from Snowflake metadata."""
    database = _database(config)
    return run_query(
        f"""
        with object_health as (
            select
                table_schema,
                table_name,
                table_type,
                coalesce(row_count, 0) as row_count,
                last_altered
            from {database}.information_schema.tables
            where table_schema in ('RAW', 'MARTS', 'ML')
        )
        select
            table_schema || '.' || table_name as object_name,
            table_type,
            row_count,
            case
                when table_type = 'BASE TABLE' and row_count > 0 then 'Pass'
                when table_type = 'VIEW' then 'Pass'
                else 'Review'
            end as status,
            last_altered
        from object_health
        order by table_schema, table_name
        """,
        config=config,
    )


def _streaming_source(config: AppConfig | None = None) -> tuple[str, str] | None:
    """Return the best available streaming object, preferring the dbt mart."""
    if object_exists("MARTS", "FACT_REALTIME_SALES", config):
        return ("MARTS", "FACT_REALTIME_SALES")
    if object_exists("RAW", "SALES_EVENTS", config):
        return ("RAW", "SALES_EVENTS")
    return None


def _streaming_columns(schema: str) -> tuple[str, str]:
    """Return store and department column names for the streaming object."""
    if schema.upper() == "MARTS":
        return ("store_id", "dept_id")
    return ("store", "dept")


def fetch_streaming_sales_metrics(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch summary metrics for Kafka-backed sales events."""
    source = _streaming_source(config)
    if source is None:
        return pd.DataFrame(
            [
                {
                    "event_count": 0,
                    "streaming_sales": 0.0,
                    "units_sold": 0,
                    "active_stores": 0,
                    "first_event_time": pd.NaT,
                    "latest_event_time": pd.NaT,
                    "source_object": "Not available",
                }
            ]
        )

    schema, table = source
    store_col, dept_col = _streaming_columns(schema)
    source_table = qualified_table(schema, table, config)
    return run_query(
        f"""
        select
            count(*) as event_count,
            coalesce(sum(sales_amount), 0) as streaming_sales,
            coalesce(sum(units_sold), 0) as units_sold,
            count(distinct {store_col}) as active_stores,
            count(distinct {dept_col}) as active_departments,
            min(event_time) as first_event_time,
            max(event_time) as latest_event_time,
            '{schema}.{table}' as source_object
        from {source_table}
        """,
        config=config,
    )


def fetch_streaming_sales_trend(config: AppConfig | None = None) -> pd.DataFrame:
    """Fetch minute-level sales event trend data."""
    source = _streaming_source(config)
    if source is None:
        return pd.DataFrame()

    schema, table = source
    source_table = qualified_table(schema, table, config)
    return run_query(
        f"""
        select
            date_trunc('minute', event_time) as event_minute,
            count(*) as events,
            coalesce(sum(sales_amount), 0) as sales_amount,
            coalesce(sum(units_sold), 0) as units_sold
        from {source_table}
        group by 1
        order by event_minute
        """,
        config=config,
    )


def fetch_recent_sales_events(config: AppConfig | None = None, limit: int = 100) -> pd.DataFrame:
    """Fetch recent Kafka-backed sales events for Streamlit drilldown."""
    source = _streaming_source(config)
    if source is None:
        return pd.DataFrame()

    schema, table = source
    store_col, dept_col = _streaming_columns(schema)
    source_table = qualified_table(schema, table, config)
    return run_query(
        f"""
        select
            event_time,
            {store_col} as store_id,
            {dept_col} as dept_id,
            sku,
            units_sold,
            sales_amount,
            channel,
            event_source,
            ingested_at
        from {source_table}
        order by coalesce(ingested_at, event_time) desc
        limit %(limit)s
        """,
        config=config,
        params={"limit": int(limit)},
    )
