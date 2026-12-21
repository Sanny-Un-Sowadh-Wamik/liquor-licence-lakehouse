select * from {{ source('gold', 'fact_licence_event') }}
