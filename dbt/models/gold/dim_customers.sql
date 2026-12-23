{{ config(materialized='incremental', unique_key='customer_id') }}

-- Customer dimension, SCD Type 1 (overwrite changed values).

SELECT
    customer_id,
    customer_unique_id,
    zip_code_prefix,
    city,
    state
FROM {{ source('silver', 'customers') }}
