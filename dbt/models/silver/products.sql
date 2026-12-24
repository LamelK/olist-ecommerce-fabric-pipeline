{{ config(materialized='incremental', unique_key='product_id', incremental_strategy='merge', file_format='delta') }}

-- Silver products: clean strings and timestamps
-- (keep only the latest version per product_id).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(product_id), '')              AS product_id,
        NULLIF(TRIM(category_name), '')           AS category_name,
        NULLIF(TRIM(category_name_english), '')   AS category_name_english,
        name_length,
        description_length,
        photos_qty,
        weight_g,
        length_cm,
        height_cm,
        width_cm,
        TO_TIMESTAMP(created_at)                  AS created_at,
        TO_TIMESTAMP(updated_at)                  AS updated_at,
        load_date
    FROM {{ source('bronze', 'products') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    product_id,
    category_name,
    category_name_english,
    name_length,
    description_length,
    photos_qty,
    weight_g,
    length_cm,
    height_cm,
    width_cm,
    created_at,
    updated_at,
    load_date,
    CURRENT_TIMESTAMP() AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
