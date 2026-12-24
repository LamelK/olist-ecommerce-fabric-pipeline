{{ config(materialized='incremental', unique_key='order_id', incremental_strategy='merge', file_format='delta') }}

-- Silver orders: clean the Bronze strings and timestamps, SCD Type 1
-- (keep only the latest version per order_id).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(order_id), '')           AS order_id,
        NULLIF(TRIM(customer_id), '')        AS customer_id,
        NULLIF(TRIM(status), '')             AS status,
        NULLIF(TRIM(final_status), '')       AS final_status,
        TO_TIMESTAMP(created_at)             AS created_at,
        TO_TIMESTAMP(updated_at)             AS updated_at,
        TO_TIMESTAMP(approved_at)            AS approved_at,
        TO_TIMESTAMP(shipped_at)             AS shipped_at,
        TO_TIMESTAMP(delivered_at)           AS delivered_at,
        TO_TIMESTAMP(estimated_delivery_at)  AS estimated_delivery_at,
        load_date
    FROM {{ source('bronze', 'orders') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    order_id,
    customer_id,
    status,
    final_status,
    created_at,
    updated_at,
    approved_at,
    shipped_at,
    delivered_at,
    estimated_delivery_at,
    load_date,
    CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
