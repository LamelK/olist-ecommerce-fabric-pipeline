{{ config(materialized='incremental', unique_key=['order_id', 'payment_sequential']) }}

-- Payment line fact, one row per payment line of an order.

SELECT
    order_id,
    payment_sequential,
    payment_type,
    payment_installments,
    payment_value
FROM {{ source('silver', 'order_payments') }}
