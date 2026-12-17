"""Demand Planner page."""

from __future__ import annotations

from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from src.app_support.streamlit_helpers import (
    apply_global_styles,
    configure_plotly_chart,
    format_compact_currency,
    format_number,
    load_data,
    render_empty_state,
    render_metric_cards,
    render_page_header,
    render_section_header,
    render_sidebar,
)
from src.utils.snowflake_queries import (
    fetch_forecast_detail,
    fetch_forecast_adjustment_detail,
    fetch_forecast_adjustment_metrics,
    fetch_forecast_adjustment_trend,
    fetch_forecast_filter_options,
    fetch_forecast_metrics,
    fetch_forecast_trend,
)

EASTERN_TZ = ZoneInfo("America/New_York")


def _all_label(value: int | None, label: str) -> str:
    return f"All {label}" if value is None else str(value)


def _format_timestamp(value: object) -> str:
    timestamp = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(timestamp):
        return "No live signal yet"
    return timestamp.tz_convert(EASTERN_TZ).strftime("%b %d, %Y %I:%M %p %Z")


st.set_page_config(page_title="Demand Planner", layout="wide")
apply_global_styles()
config = render_sidebar()

render_page_header(
    "Demand Planner",
    "Forecast control room",
    "Model output, error tracking, and store-department demand trends aggregated directly in Snowflake.",
    ["Actual vs forecast", "WAPE", "Realtime signal"],
)

options = load_data(fetch_forecast_filter_options, config)
if options.empty:
    render_empty_state("No forecast data", "Load ML outputs and run dbt to populate MARTS.FACT_FORECAST.")
    st.stop()

store_options: list[int | None] = [None] + sorted(options["store_id"].dropna().astype(int).unique().tolist())
dept_options: list[int | None] = [None] + sorted(options["dept_id"].dropna().astype(int).unique().tolist())
horizon_values = sorted(options["horizon_days"].dropna().astype(int).unique().tolist())
horizon_options: list[int | None] = [None] + horizon_values
horizon_default_index = horizon_options.index(0) if 0 in horizon_options else 0

render_section_header("Forecast Filters", "Scope the model results without pulling the full table into the app.")
with st.container(border=True):
    filter_cols = st.columns([1, 1, 1, 1])
    selected_store = filter_cols[0].selectbox(
        "Store",
        store_options,
        format_func=lambda value: _all_label(value, "stores"),
    )
    selected_dept = filter_cols[1].selectbox(
        "Department",
        dept_options,
        format_func=lambda value: _all_label(value, "departments"),
    )
    selected_horizon = filter_cols[2].selectbox(
        "Forecast Horizon",
        horizon_options,
        index=horizon_default_index,
        format_func=lambda value: "All horizons" if value is None else f"{value} days",
    )
    detail_limit = filter_cols[3].selectbox("Detail Rows", [100, 250, 500, 1000], index=1)

metrics = load_data(
    fetch_forecast_metrics,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
)
trend = load_data(
    fetch_forecast_trend,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
)
detail = load_data(
    fetch_forecast_detail,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
    limit=detail_limit,
)
adjustment_metrics = load_data(
    fetch_forecast_adjustment_metrics,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
    loading_message="Blending realtime signal with forecast outputs...",
)
adjustment_trend = load_data(
    fetch_forecast_adjustment_trend,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
    loading_message="Loading live-adjusted forecast trend...",
)
adjustment_detail = load_data(
    fetch_forecast_adjustment_detail,
    config,
    store_id=selected_store,
    dept_id=selected_dept,
    horizon_days=selected_horizon,
    limit=detail_limit,
    loading_message="Loading realtime forecast detail...",
)

if metrics.empty:
    render_empty_state("No matching rows", "Adjust filters to broaden the forecast scope.")
    st.stop()

metric_row = metrics.iloc[0]
wape = metric_row.get("wape")
render_metric_cards(
    [
        {"label": "Predicted Demand", "value": format_compact_currency(metric_row.get("predicted_demand")), "helper": "Model estimate", "tone": "teal"},
        {"label": "Actual Demand", "value": format_compact_currency(metric_row.get("actual_demand")), "helper": "Observed sales demand", "tone": "blue"},
        {"label": "WAPE", "value": "N/A" if wape is None or wape != wape else f"{float(wape):.1%}", "helper": "Weighted error", "tone": "amber"},
        {"label": "Forecast Rows", "value": format_number(metric_row.get("forecast_rows")), "helper": "Rows in current scope", "tone": "green"},
    ]
)

render_section_header("Realtime Forecast Signal", "Kafka sales events rolled into a weekly demand signal and blended with the latest forecast.")
if adjustment_metrics.empty:
    render_empty_state(
        "No realtime forecast bridge yet",
        "Run the streaming services, then build dbt models: stg_sales_events, fact_realtime_sales, and fact_realtime_demand_signal.",
    )
else:
    adjustment_row = adjustment_metrics.iloc[0]
    render_metric_cards(
        [
            {
                "label": "Baseline Forecast",
                "value": format_compact_currency(adjustment_row.get("baseline_predicted_demand")),
                "helper": "Latest model demand",
                "tone": "blue",
            },
            {
                "label": "Live Adjustment",
                "value": format_compact_currency(adjustment_row.get("live_adjustment")),
                "helper": "Capped at 35% per row",
                "tone": "lime",
            },
            {
                "label": "Adjusted Forecast",
                "value": format_compact_currency(adjustment_row.get("live_adjusted_demand")),
                "helper": "Baseline plus signal",
                "tone": "mint",
            },
            {
                "label": "Latest Signal",
                "value": _format_timestamp(adjustment_row.get("latest_signal_time")),
                "helper": f"{format_number(adjustment_row.get('signal_rows'))} rows with events",
                "tone": "amber",
            },
        ]
    )

    signal_chart_col, signal_table_col = st.columns([1.15, 1])
    with signal_chart_col:
        render_section_header("Baseline vs Live-Adjusted", "Forecast lift from the most recent streaming demand signal.")
        if adjustment_trend.empty:
            render_empty_state("No adjustment trend", "Realtime signal rows are not available for the selected scope.")
        else:
            signal_chart = adjustment_trend.melt(
                id_vars=["forecast_date"],
                value_vars=["baseline_predicted_demand", "live_adjusted_demand"],
                var_name="series",
                value_name="demand",
            )
            fig = px.line(signal_chart, x="forecast_date", y="demand", color="series", markers=True)
            fig.update_layout(yaxis_title="Demand", xaxis_title=None)
            configure_plotly_chart(fig, height=340)
            st.plotly_chart(fig, use_container_width=True)
    with signal_table_col:
        render_section_header("Live Signal Drivers", "Store-department rows receiving the largest forecast lift.")
        if adjustment_detail.empty:
            render_empty_state("No signal drivers", "No realtime demand signal rows match the selected scope.")
        else:
            adjustment_view = adjustment_detail.copy()
            if "latest_event_time" in adjustment_view.columns:
                adjustment_view["latest_event_time"] = adjustment_view["latest_event_time"].map(_format_timestamp)
            st.dataframe(
                adjustment_view[
                    [
                        "store_id",
                        "dept_id",
                        "baseline_predicted_demand",
                        "realtime_sales_signal",
                        "live_adjustment",
                        "live_adjusted_demand",
                        "event_count",
                        "latest_event_time",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )

chart_col, table_col = st.columns([1.35, 1])
with chart_col:
    render_section_header("Weekly Actual vs Forecast", "Trend comparison for the selected scope.")
    if trend.empty:
        render_empty_state("No trend data", "No forecast dates match the selected filters.")
    else:
        chart_df = trend.melt(
            id_vars=["forecast_date"],
            value_vars=["actual_demand", "predicted_demand"],
            var_name="series",
            value_name="demand",
        ).dropna(subset=["demand"])
        fig = px.line(chart_df, x="forecast_date", y="demand", color="series", markers=False)
        fig.update_layout(yaxis_title="Demand", xaxis_title=None)
        configure_plotly_chart(fig, height=430)
        st.plotly_chart(fig, use_container_width=True)

with table_col:
    render_section_header("Forecast Detail", "Recent forecast rows from Snowflake.")
    if detail.empty:
        render_empty_state("No detail rows", "No forecast rows match the current filters.")
    else:
        st.dataframe(
            detail[
                [
                    "forecast_date",
                    "store_id",
                    "dept_id",
                    "horizon_days",
                    "actual_demand",
                    "predicted_demand",
                    "forecast_error",
                    "absolute_error",
                    "model_version",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

if not trend.empty and "wape" in trend.columns:
    render_section_header("Weekly Error", "Weighted absolute percentage error by forecast date.")
    error_df = trend.dropna(subset=["wape"]).copy()
    if error_df.empty:
        render_empty_state("No WAPE", "WAPE is not available for unscored future horizon rows.")
    else:
        fig = px.bar(error_df, x="forecast_date", y="wape")
        fig.update_layout(yaxis_title="WAPE", xaxis_title=None)
        configure_plotly_chart(fig, height=320)
        st.plotly_chart(fig, use_container_width=True)
