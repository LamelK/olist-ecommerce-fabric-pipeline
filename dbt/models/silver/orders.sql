{{ config(materialized='incremental', unique_key='order_id', incremental_strategy='merge') }}

-- Silver orders: clean the Bronze strings and timestamps, SCD Type 1.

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
    load_date,
    CURRENT_TIMESTAMP()                  AS ingestion_timestamp
FROM {{ source('bronze', 'orders') }}
{% if is_incremental() %}
WHERE load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
