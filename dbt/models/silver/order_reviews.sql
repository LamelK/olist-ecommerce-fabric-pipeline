{{ config(materialized='incremental', unique_key=['review_id', 'order_id'], incremental_strategy='merge') }}

-- Silver order reviews: clean strings and timestamps
-- (keep only the latest version per review_id + order_id).

WITH cleaned AS (
    SELECT
        NULLIF(TRIM(review_id), '')       AS review_id,
        NULLIF(TRIM(order_id), '')        AS order_id,
        review_score,
        NULLIF(TRIM(comment_title), '')   AS comment_title,
        NULLIF(TRIM(comment_message), '') AS comment_message,
        TRY_CONVERT(DATETIME2(6), created_at) AS created_at,
        TRY_CONVERT(DATETIME2(6), updated_at) AS updated_at,
        TRY_CONVERT(DATETIME2(6), answered_at) AS answered_at,
        load_date
    FROM {{ source('bronze', 'order_reviews') }}
),

deduped AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY review_id, order_id ORDER BY load_date DESC) AS rn
    FROM cleaned
)

SELECT
    review_id,
    order_id,
    review_score,
    comment_title,
    comment_message,
    created_at,
    updated_at,
    answered_at,
    load_date,
    CAST(SYSUTCDATETIME() AS DATETIME2(6)) AS ingestion_timestamp
FROM deduped
WHERE rn = 1
{% if is_incremental() %}
  AND load_date > (SELECT COALESCE(MAX(load_date), CAST('1900-01-01' AS DATE)) FROM {{ this }})
{% endif %}
