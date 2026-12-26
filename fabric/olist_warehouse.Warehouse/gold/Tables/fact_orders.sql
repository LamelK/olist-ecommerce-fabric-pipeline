CREATE TABLE [gold].[fact_orders] (
    [order_id]              VARCHAR (MAX)   NULL,
    [customer_id]           VARCHAR (MAX)   NULL,
    [order_date_key]        INT             NULL,
    [status]                VARCHAR (MAX)   NULL,
    [final_status]          VARCHAR (MAX)   NULL,
    [approved_at]           DATETIME2 (6)   NULL,
    [shipped_at]            DATETIME2 (6)   NULL,
    [delivered_at]          DATETIME2 (6)   NULL,
    [estimated_delivery_at] DATETIME2 (6)   NULL,
    [item_total]            DECIMAL (38, 2) NULL,
    [revenue_amount]        DECIMAL (38, 2) NULL,
    [delivery_days]         INT             NULL
);


GO