{{ config(materialized='incremental', unique_key=['order_id', 'payment_sequential'], incremental_strategy='merge') }}

-- Silver order payments: clean strings, cast money to decimal(10,2).

SELECT
    NULLIF(TRIM(order_id), '')            AS order_id,
    payment_sequential,
    NULLIF(TRIM(payment_type), '')        AS payment_type,
    payment_installments,
    CAST(payment_value AS DECIMAL(10, 2)) AS payment_value,
    TO_TIMESTAMP(created_at)              AS created_at,
    TO_TIMESTAMP(updated_at)              AS updated_at,
    load_date,
    CURRENT_TIMESTAMP()                   AS ingestion_timestamp
FROM {{ source('bronze', 'order_payments') }}
{% if is_incremental() %}
WHERE load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
