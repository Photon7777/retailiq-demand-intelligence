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
    try_cast(created_at as timestamp_ntz) as created_at
from {{ source('ml', 'sales_anomalies') }}
