with source as (
    select * from {{ source('raw', 'inventory') }}
)

select
    store::int as store_id,
    dept::int as dept_id,
    date::date as inventory_date,
    sku::string as sku,
    available_inventory::double as available_inventory,
    safety_stock_units::double as safety_stock_units,
    reorder_point_units::double as reorder_point_units,
    _source_file as source_file,
    _ingested_at as loaded_at
from source
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, dept, date order by _ingested_at desc, _source_file desc) = 1
