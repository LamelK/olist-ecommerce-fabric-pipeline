{{ config(materialized='incremental', unique_key='month', incremental_strategy='merge') }}

-- Silver IPCA: monthly inflation index, keep the latest version per month.

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(month), '')              AS month,
        CAST(ipca_index AS DECIMAL(18, 6))   AS ipca_index,
        load_date
    FROM {{ source('bronze', 'ipca') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY month ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    month,
    ipca_index,
    load_date,
    CAST(SYSUTCDATETIME() AS DATETIME2(6)) AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}