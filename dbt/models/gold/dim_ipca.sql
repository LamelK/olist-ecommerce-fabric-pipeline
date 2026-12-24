{{ config(materialized='incremental', unique_key='month') }}

-- IPCA monthly index, one row per month.

SELECT
    CAST(REPLACE(month, '-', '') AS INT) AS month_key,
    month,
    ipca_index
FROM {{ ref('ipca') }}
