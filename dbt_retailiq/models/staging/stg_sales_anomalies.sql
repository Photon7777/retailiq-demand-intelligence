select
    store::int as store_id,
    dept::int as dept_id,
    sales_date::date as sales_date,
    weekly_sales::double as weekly_sales,
    anomaly_score::double as anomaly_score,
    is_anomaly::boolean as is_anomaly,
    severity::string as severity,
    direction::string as direction,
    model_version::string as model_version,
    try_cast(created_at as timestamp_ntz) as created_at,
    _source_file as source_file,
    _ingested_at as loaded_at
from {{ source('ml', 'sales_anomalies') }}
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, dept, sales_date order by _ingested_at desc, _source_file desc) = 1
