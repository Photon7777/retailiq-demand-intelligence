with realtime_sales as (
    select * from {{ ref('fact_realtime_sales') }}
),

weekly_signal as (
    select
        store_id,
        dept_id,
        date_trunc('week', event_time)::date as demand_week,
        min(event_time) as first_event_time,
        max(event_time) as latest_event_time,
        count(*) as event_count,
        sum(units_sold) as units_sold,
        sum(sales_amount) as realtime_sales_amount,
        avg(sales_amount) as avg_event_sales_amount,
        count(distinct sku) as active_skus,
        count(distinct channel) as active_channels
    from realtime_sales
    group by 1, 2, 3
)

select
    store_id,
    dept_id,
    demand_week,
    first_event_time,
    latest_event_time,
    event_count,
    units_sold,
    realtime_sales_amount,
    avg_event_sales_amount,
    active_skus,
    active_channels,
    current_timestamp() as mart_loaded_at
from weekly_signal
