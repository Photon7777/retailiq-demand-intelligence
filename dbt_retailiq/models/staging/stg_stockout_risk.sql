select
    store::int as store_id,
    dept::int as dept_id,
    risk_date::date as risk_date,
    predicted_demand::double as predicted_demand,
    available_inventory::double as available_inventory,
    stockout_risk_score::double as stockout_risk_score,
    risk_category::string as risk_category,
    recommended_action::string as recommended_action,
    model_version::string as model_version,
    try_cast(created_at as timestamp_ntz) as created_at,
    _source_file as source_file,
    _ingested_at as loaded_at
from {{ source('ml', 'stockout_risk') }}
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, dept, risk_date order by _ingested_at desc, _source_file desc) = 1
