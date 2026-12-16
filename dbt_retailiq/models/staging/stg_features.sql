with source as (
    select * from {{ source('raw', 'features') }}
)

select
    store::int as store_id,
    date::date as feature_date,
    temperature::double as temperature,
    fuel_price::double as fuel_price,
    markdown1::double as markdown1,
    markdown2::double as markdown2,
    markdown3::double as markdown3,
    markdown4::double as markdown4,
    markdown5::double as markdown5,
    cpi::double as cpi,
    unemployment::double as unemployment,
    isholiday::boolean as is_holiday,
    _source_file as source_file,
    _ingested_at as loaded_at
from source
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store, date order by _ingested_at desc, _source_file desc) = 1
