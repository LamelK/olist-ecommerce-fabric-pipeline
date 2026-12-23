{{ config(materialized='incremental', unique_key=['order_id', 'order_item_id'], incremental_strategy='merge') }}

-- Silver order items: clean strings, cast money to decimal(10,2).

SELECT
    NULLIF(TRIM(order_id), '')            AS order_id,
    order_item_id,
    NULLIF(TRIM(product_id), '')          AS product_id,
    NULLIF(TRIM(seller_id), '')           AS seller_id,
    TO_TIMESTAMP(shipping_limit_at)       AS shipping_limit_at,
    CAST(price AS DECIMAL(10, 2))         AS price,
    CAST(freight_value AS DECIMAL(10, 2)) AS freight_value,
    TO_TIMESTAMP(created_at)              AS created_at,
    TO_TIMESTAMP(updated_at)              AS updated_at,
    load_date,
    CURRENT_TIMESTAMP()                   AS ingestion_timestamp
FROM {{ source('bronze', 'order_items') }}
{% if is_incremental() %}
WHERE load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
