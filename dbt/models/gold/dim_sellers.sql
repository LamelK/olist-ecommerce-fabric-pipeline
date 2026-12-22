{{ config(materialized='incremental', unique_key='seller_id') }}

-- Seller dimension, SCD Type 1.

SELECT
    seller_id,
    zip_code_prefix,
    city,
    state
FROM {{ source('silver', 'sellers') }}
