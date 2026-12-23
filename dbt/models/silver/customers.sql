{{ config(materialized='incremental', unique_key='customer_id', incremental_strategy='merge') }}

-- Silver customers: clean strings, standardize city and state.

SELECT
    NULLIF(TRIM(customer_id), '')        AS customer_id,
    NULLIF(TRIM(customer_unique_id), '') AS customer_unique_id,
    NULLIF(TRIM(zip_code_prefix), '')    AS zip_code_prefix,
    INITCAP(NULLIF(TRIM(city), ''))      AS city,
    UPPER(NULLIF(TRIM(state), ''))       AS state,
    TO_TIMESTAMP(created_at)             AS created_at,
    TO_TIMESTAMP(updated_at)             AS updated_at,
    load_date,
    CURRENT_TIMESTAMP()                  AS ingestion_timestamp
FROM {{ source('bronze', 'customers') }}
{% if is_incremental() %}
WHERE load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
