select
    event_id,
    event_time,
    to_date(event_time) as event_date,
    date_trunc('minute', event_time) as event_minute,
    store_id,
    dept_id,
    sku,
    units_sold,
    sales_amount,
    channel,
    event_source,
    ingested_at
from {{ ref('stg_sales_events') }}

