{{ config(enabled=false, materialized='incremental', unique_key='month') }}

-- IPCA monthly index, one row per month.
-- Disabled until the external IPCA source table is loaded.

SELECT
    CAST(REPLACE(month, '-', '') AS INT) AS month_key,  -- "2016-09" -> 201609
    month,
    ipca_index
FROM {{ source('silver', 'ipca') }}
