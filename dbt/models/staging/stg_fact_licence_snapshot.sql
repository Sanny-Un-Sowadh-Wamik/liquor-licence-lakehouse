select * from {{ source('gold', 'fact_licence_snapshot') }}
