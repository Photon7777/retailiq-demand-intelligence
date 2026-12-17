with source as (
    select * from {{ source('raw', 'sales') }}
)

select
    store::int as store_id,
    dept::int as dept_id,
    date::date as sales_date,
    weekly_sales::double as weekly_sales,
    isholiday::boolean as is_holiday,
    _source_file as source_file,
    _ingested_at as loaded_at
from source
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, dept, date order by _ingested_at desc, _source_file desc) = 1
