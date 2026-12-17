with source as (
    select * from {{ source('raw', 'stores') }}
)

select
    store::int as store_id,
    type::string as store_type,
    size::int as store_size,
    _source_file as source_file,
    _ingested_at as loaded_at
from source
-- one row per key: a file delivered twice lands twice in Bronze, once here
qualify row_number() over (partition by store order by _ingested_at desc, _source_file desc) = 1
