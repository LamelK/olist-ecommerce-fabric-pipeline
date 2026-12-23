{{ config(materialized='incremental', unique_key=['order_id', 'order_item_id']) }}

-- Item line fact, one row per item line of an order.

SELECT
    order_id,
    order_item_id,
    product_id,
    seller_id,
    price,
    freight_value,
    price + freight_value AS line_total
FROM {{ source('silver', 'order_items') }}
