{{ config(materialized='incremental', unique_key=['order_id', 'payment_sequential'], incremental_strategy='merge', file_format='delta') }}

-- Silver order payments: clean strings, cast money to decimal(10,2)
-- (keep only the latest version per order_id + payment_sequential).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(order_id), '')            AS order_id,
        payment_sequential,
        NULLIF(TRIM(payment_type), '')        AS payment_type,
        payment_installments,
        CAST(payment_value AS DECIMAL(10, 2)) AS payment_value,
        TO_TIMESTAMP(created_at)              AS created_at,
        TO_TIMESTAMP(updated_at)              AS updated_at,
        load_date
    FROM {{ source('bronze', 'order_payments') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY order_id, payment_sequential ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    order_id,
    payment_sequential,
    payment_type,
    payment_installments,
    payment_value,
    created_at,
    updated_at,
    load_date,
    CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
