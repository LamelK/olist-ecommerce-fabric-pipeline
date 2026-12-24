{{ config(materialized='incremental', unique_key='category_name', incremental_strategy='merge', file_format='delta') }}

-- Silver category translations: a small lookup table, cleaned strings
-- (keep only the latest version per category_name).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(category_name), '')         AS category_name,
        NULLIF(TRIM(category_name_english), '') AS category_name_english,
        load_date
    FROM {{ source('bronze', 'category_translations') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY category_name ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    category_name,
    category_name_english,
    load_date,
    CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
