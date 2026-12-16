"""Live Sales Stream page."""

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

from src.app_support.streamlit_helpers import (  # noqa: E402
    apply_global_styles,
    configure_plotly_chart,
    format_compact_currency,
    format_number,
    load_data,
    render_action_cards,
    render_empty_state,
    render_metric_cards,
    render_page_header,
    render_pipeline_rail,
    render_section_header,
    render_sidebar,
    render_status_grid,
)
from src.utils.snowflake_queries import (  # noqa: E402
    fetch_recent_sales_events,
    fetch_realtime_demand_signal_metrics,
    fetch_streaming_sales_metrics,
    fetch_streaming_sales_trend,
)


EASTERN_TZ = ZoneInfo("America/New_York")
MONTH_ABBR = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _format_timestamp(value: object) -> str:
    try:
        timestamp = pd.to_datetime(value, errors="coerce", utc=True)
    except (OverflowError, ValueError, TypeError, NotImplementedError):
        return "Not available"

    if pd.isna(timestamp):
        return "Not available"

    try:
        eastern = timestamp.tz_convert(EASTERN_TZ)
        return eastern.strftime("%b %d, %Y %I:%M %p %Z")
    except (OverflowError, ValueError, TypeError, NotImplementedError):
        month_name = MONTH_ABBR[timestamp.month - 1] if 1 <= timestamp.month <= 12 else "Date"
        hour_12 = timestamp.hour % 12 or 12
        am_pm = "AM" if timestamp.hour < 12 else "PM"
        return f"{month_name} {timestamp.day:02d}, {timestamp.year} {hour_12:02d}:{timestamp.minute:02d} {am_pm} UTC"


st.set_page_config(page_title="Live Sales Stream", layout="wide")
apply_global_styles()
config = render_sidebar()

render_page_header(
    "Live Sales Stream",
    "Kafka event layer",
    "An automated local Kafka stream that simulates point-of-sale events, lands them in Snowflake, and feeds a weekly realtime demand signal.",
    ["Kafka services", "RAW.SALES_EVENTS", "FACT_REALTIME_DEMAND_SIGNAL", "Forecast bridge"],
)

metrics = load_data(fetch_streaming_sales_metrics, config, loading_message="Loading streaming sales metrics...")
signal_metrics = load_data(fetch_realtime_demand_signal_metrics, config, loading_message="Loading realtime demand signal...")
trend = load_data(fetch_streaming_sales_trend, config, loading_message="Loading event trend...")
recent_events = load_data(fetch_recent_sales_events, config, limit=150, loading_message="Loading recent sales events...")

metric_values = metrics.iloc[0] if not metrics.empty else {}
signal_values = signal_metrics.iloc[0] if not signal_metrics.empty else {}
latest_event = _format_timestamp(metric_values.get("latest_event_time"))

render_metric_cards(
    [
        {"label": "Stream Events", "value": format_number(metric_values.get("event_count")), "helper": metric_values.get("source_object", "Kafka landing table"), "tone": "lime"},
        {"label": "Streaming Sales", "value": format_compact_currency(metric_values.get("streaming_sales")), "helper": "Sum of event sales", "tone": "blue"},
        {"label": "Demand Signals", "value": format_number(signal_values.get("signal_rows")), "helper": "Weekly store-dept rows", "tone": "mint"},
        {"label": "Latest Event", "value": latest_event, "helper": "Converted to Eastern Time", "tone": "amber"},
    ]
)

render_status_grid(
    [
        ("Broker", "Kafka profile"),
        ("Producer", "Auto sales simulator"),
        ("Consumer", "Auto Snowflake loader"),
        ("Mart", "FACT_REALTIME_SALES"),
        ("Signal", "FACT_REALTIME_DEMAND_SIGNAL"),
    ]
)

render_section_header("Streaming Path", "How real-time events move through the RetailIQ stack.")
render_pipeline_rail(
    [
        ("Sales event", "Synthetic POS-like events seeded from Walmart stores"),
        ("Kafka topic", "retailiq.sales.events on the local broker"),
        ("Consumer", "Validated JSON batches written with write_pandas"),
        ("Snowflake RAW", "Auditable RAW.SALES_EVENTS landing table"),
        ("dbt mart", "FACT_REALTIME_SALES typed for dashboards"),
        ("Demand signal", "Weekly store-department signal for forecast adjustment"),
        ("Streamlit", "Event health, trend, forecast bridge, and drilldown views"),
    ]
)

trend_col, runbook_col = st.columns([1.25, 1])
with trend_col:
    render_section_header("Event Trend", "Minute-level event volume and sales amount.")
    if trend.empty:
        render_empty_state("No stream events yet", "Start Kafka, publish sales events, run the Snowflake consumer, then run dbt.")
    else:
        fig = px.bar(trend, x="event_minute", y="events", color="sales_amount", color_continuous_scale="Viridis")
        fig.update_layout(xaxis_title=None, yaxis_title="Events", coloraxis_colorbar_title="Sales")
        configure_plotly_chart(fig, height=360)
        st.plotly_chart(fig, use_container_width=True)

with runbook_col:
    render_section_header("Local Runbook", "Commands for a controlled streaming demo.")
    st.code(
        """docker compose --profile streaming up -d kafka kafka-ui kafka-producer kafka-consumer
cd dbt_retailiq
dbt run --select stg_sales_events fact_realtime_sales fact_realtime_demand_signal""",
        language="bash",
    )
    st.caption("Kafka UI runs locally at http://localhost:8082. Stop the automated services with docker compose --profile streaming down.")

tab_events, tab_notes = st.tabs(["Recent Events", "Operating Notes"])

with tab_events:
    render_section_header("Recent Sales Events", "Latest events loaded from Snowflake.")
    if recent_events.empty:
        render_empty_state("No recent events", "After the consumer loads rows, event details will appear here.")
    else:
        event_view = recent_events.copy()
        for column in ("event_time", "ingested_at"):
            if column in event_view.columns:
                event_view[column] = event_view[column].map(_format_timestamp)
        st.dataframe(event_view, use_container_width=True, hide_index=True)

with tab_notes:
    render_section_header("Why Kafka Is Here", "A streaming companion to the batch demand pipeline.")
    render_action_cards(
        [
            ("Real-time signal", "Shows how live sales events can update operational monitoring without waiting for the daily batch cycle."),
            ("Warehouse governed", "Events still land in Snowflake and are promoted through dbt, keeping the analytics contract consistent."),
            ("Forecast bridge", "The weekly realtime demand signal can lift baseline forecasts on the Demand Planner page."),
        ]
    )
