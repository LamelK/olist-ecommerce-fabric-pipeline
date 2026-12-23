{{ config(materialized='incremental', unique_key='category_name', incremental_strategy='merge') }}

-- Silver category translations: a small lookup table, cleaned strings.

SELECT
    NULLIF(TRIM(category_name), '')         AS category_name,
    NULLIF(TRIM(category_name_english), '') AS category_name_english,
    load_date,
    CURRENT_TIMESTAMP()                     AS ingestion_timestamp
FROM {{ source('bronze', 'category_translations') }}
{% if is_incremental() %}
WHERE load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
