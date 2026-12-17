with source as (
    select * from {{ source('raw', 'sales_events') }}
)

select
    event_id::string as event_id,
    event_time::timestamp_ntz as event_time,
    store::int as store_id,
    dept::int as dept_id,
    sku::string as sku,
    units_sold::int as units_sold,
    sales_amount::double as sales_amount,
    lower(channel)::string as channel,
    event_source::string as event_source,
    ingested_at::timestamp_ntz as ingested_at
from source

