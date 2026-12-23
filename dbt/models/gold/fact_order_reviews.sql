{{ config(materialized='incremental', unique_key=['review_id', 'order_id']) }}

-- Review fact, one row per review. The key is composite because the raw
-- CSV repeats review_id 814.

SELECT
    review_id,
    order_id,
    review_score,
    comment_title,
    comment_message,
    answered_at
FROM {{ source('silver', 'order_reviews') }}
