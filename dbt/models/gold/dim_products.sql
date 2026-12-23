{{ config(materialized='incremental', unique_key='product_id') }}

-- Product dimension. Category translation is folded in as category_name_english.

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
    width_cm
FROM {{ source('silver', 'products') }}
