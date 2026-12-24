{{ config(enabled=false, materialized='incremental', unique_key='month') }}

-- IPCA monthly index, one row per month.
-- Disabled until the external IPCA source table is loaded.
-- When re-enabled, add a Silver ipca model and change this to ref('ipca').

SELECT
    CAST(REPLACE(month, '-', '') AS INT) AS month_key,  -- "2016-09" -> 201609
    month,
    ipca_index
FROM olist_lakehouse.silver.ipca
