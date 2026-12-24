{{ config(materialized='incremental', unique_key=['order_id', 'order_item_id'], incremental_strategy='merge') }}

-- Silver order items: clean strings, cast money to decimal(10,2)
-- (keep only the latest version per order_id + order_item_id).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(order_id), '')            AS order_id,
        order_item_id,
        NULLIF(TRIM(product_id), '')          AS product_id,
        NULLIF(TRIM(seller_id), '')           AS seller_id,
        TRY_CONVERT(DATETIME2(6), shipping_limit_at) AS shipping_limit_at,
        CAST(price AS DECIMAL(10, 2))         AS price,
        CAST(freight_value AS DECIMAL(10, 2)) AS freight_value,
        TRY_CONVERT(DATETIME2(6), created_at) AS created_at,
        TRY_CONVERT(DATETIME2(6), updated_at) AS updated_at,
        load_date
    FROM {{ source('bronze', 'order_items') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id, order_item_id ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    order_id,
    order_item_id,
    product_id,
    seller_id,
    shipping_limit_at,
    price,
    freight_value,
    created_at,
    updated_at,
    load_date,
    CAST(SYSUTCDATETIME() AS DATETIME2(6)) AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
