with source as (
    select * from {{ source('raw', 'sales_events') }}
)

select
    event_id::varchar as event_id,
    event_time::timestamp_ntz as event_time,
    store::number as store_id,
    dept::number as dept_id,
    sku::varchar as sku,
    units_sold::number as units_sold,
    sales_amount::float as sales_amount,
    lower(channel)::varchar as channel,
    event_source::varchar as event_source,
    ingested_at::timestamp_ntz as ingested_at
from source

