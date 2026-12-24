{{ config(materialized='incremental', unique_key='order_id') }}

-- Order fact, one row per order.
-- status is the simulated lifecycle state rebuilt from milestone dates;
-- final_status is the original Olist order_status from the CSV, including
-- outcomes such as canceled and unavailable that have no event timestamp.
-- Items and payments are aggregated separately, then joined once, so
-- nothing gets multiplied (grain rule).

SELECT
    o.order_id,
    o.customer_id,
    CAST(CONVERT(VARCHAR(8), o.created_at, 112) AS INT) AS order_date_key,
    o.status,
    o.final_status,
    o.approved_at,
    o.shipped_at,
    o.delivered_at,
    o.estimated_delivery_at,
    i.item_total,
    p.revenue_amount,
    DATEDIFF(DAY, o.approved_at, o.delivered_at) AS delivery_days
FROM {{ ref('orders') }} AS o
LEFT JOIN (
    SELECT order_id, SUM(price + freight_value) AS item_total
    FROM {{ ref('order_items') }}
    GROUP BY order_id
) AS i ON i.order_id = o.order_id
LEFT JOIN (
    SELECT order_id, SUM(payment_value) AS revenue_amount
    FROM {{ ref('order_payments') }}
    GROUP BY order_id
) AS p ON p.order_id = o.order_id
