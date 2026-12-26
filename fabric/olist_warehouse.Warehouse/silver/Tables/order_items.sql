CREATE TABLE [silver].[order_items] (
    [order_id]            VARCHAR (MAX)   NULL,
    [order_item_id]       INT             NULL,
    [product_id]          VARCHAR (MAX)   NULL,
    [seller_id]           VARCHAR (MAX)   NULL,
    [shipping_limit_at]   DATETIME2 (6)   NULL,
    [price]               DECIMAL (10, 2) NULL,
    [freight_value]       DECIMAL (10, 2) NULL,
    [created_at]          DATETIME2 (6)   NULL,
    [updated_at]          DATETIME2 (6)   NULL,
    [load_date]           DATE            NULL,
    [ingestion_timestamp] DATETIME2 (6)   NULL
);


GO