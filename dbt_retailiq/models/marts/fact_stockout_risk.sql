select * except (source_file, loaded_at)
from {{ ref('stg_stockout_risk') }}
