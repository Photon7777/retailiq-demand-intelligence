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

