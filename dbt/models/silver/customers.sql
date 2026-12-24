{{ config(materialized='incremental', unique_key='customer_id', incremental_strategy='merge', file_format='delta') }}

-- Silver customers: clean strings, standardize city and state
-- (keep only the latest version per customer_id).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(customer_id), '')        AS customer_id,
        NULLIF(TRIM(customer_unique_id), '') AS customer_unique_id,
        NULLIF(TRIM(zip_code_prefix), '')    AS zip_code_prefix,
        INITCAP(NULLIF(TRIM(city), ''))      AS city,
        UPPER(NULLIF(TRIM(state), ''))       AS state,
        TO_TIMESTAMP(created_at)             AS created_at,
        TO_TIMESTAMP(updated_at)             AS updated_at,
        load_date
    FROM {{ source('bronze', 'customers') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    customer_id,
    customer_unique_id,
    zip_code_prefix,
    city,
    state,
    created_at,
    updated_at,
    load_date,
    CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
