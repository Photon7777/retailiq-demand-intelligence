select
    store::int as store_id,
    dept::int as dept_id,
    forecast_date::date as forecast_date,
    horizon_days::int as horizon_days,
    predicted_demand::double as predicted_demand,
    actual_demand::double as actual_demand,
    prediction_interval_lower::double as prediction_interval_lower,
    prediction_interval_upper::double as prediction_interval_upper,
    model_name::string as model_name,
    model_version::string as model_version,
    try_cast(trained_at as timestamp_ntz) as trained_at,
    try_cast(created_at as timestamp_ntz) as created_at,
    _source_file as source_file,
    _ingested_at as loaded_at
from {{ source('ml', 'demand_forecasts') }}
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, dept, forecast_date, horizon_days order by _ingested_at desc, _source_file desc) = 1
