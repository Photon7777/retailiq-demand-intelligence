"""Source-side control totals for the Databricks migration (plan step A1).

For each landed CSV: row count, distinct key count, sum of the main measure,
nulls in that measure, and min/max date. Bronze is reconciled against this in A4.

    python scripts/build_source_manifest.py
    databricks fs cp data/source_manifest.json dbfs:/Volumes/retailiq/landing/files/source_manifest.json --overwrite
"""

import glob
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

# source: (path under data/, key columns, measure column, date column)
SOURCES = {
    "sales": ("processed/*/sales.csv", ["Store", "Dept", "Date"], "Weekly_Sales", "Date"),
    "inventory": ("processed/*/inventory.csv", ["Store", "Dept", "Date"], "Available_Inventory", "Date"),
    "features": ("processed/*/features.csv", ["Store", "Date"], "Fuel_Price", "Date"),
    "weather": ("processed/*/weather.csv", ["Store", "Date"], "Precipitation", "Date"),
    "stores": ("processed/*/stores.csv", ["Store"], "Size", None),
    "ml/demand_forecasts": ("ml_outputs/demand_forecasts.csv", ["Store", "Dept", "Forecast_Date", "Horizon_Days"], "Predicted_Demand", "Forecast_Date"),
    "ml/sales_anomalies": ("ml_outputs/sales_anomalies.csv", ["Store", "Dept", "Sales_Date"], "Weekly_Sales", "Sales_Date"),
    "ml/stockout_risk": ("ml_outputs/stockout_risk.csv", ["Store", "Dept", "Risk_Date"], "Stockout_Risk_Score", "Risk_Date"),
}


def summarize(path, keys, measure, date_col=None):
    df = pd.read_csv(path)
    values = df[measure].dropna()
    finite = [v for v in values if math.isfinite(v)]  # stockout scores hold inf where inventory is 0
    out = {
        "file": Path(path).name,
        "row_count": len(df),
        "key_columns": keys,
        "distinct_keys": len(df[keys].drop_duplicates()),
        "measure": measure,
        "measure_sum": round(math.fsum(finite), 4),  # finite values only; fsum is exact and order-independent
        "measure_nulls": int(df[measure].isna().sum()),
        "measure_infinite": len(values) - len(finite),
    }
    if date_col:
        out.update(date_column=date_col, min_date=str(df[date_col].min()), max_date=str(df[date_col].max()))
    return out


def main():
    manifest = {"built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sources": {}}
    for source, (pattern, keys, measure, date_col) in SOURCES.items():
        (path,) = glob.glob(str(ROOT / "data" / pattern))  # exactly one match, or fail loudly
        manifest["sources"][source] = summarize(path, keys, measure, date_col)
    out = ROOT / "data" / "source_manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {out.relative_to(ROOT)} ({len(manifest['sources'])} sources)")


if __name__ == "__main__":
    main()
