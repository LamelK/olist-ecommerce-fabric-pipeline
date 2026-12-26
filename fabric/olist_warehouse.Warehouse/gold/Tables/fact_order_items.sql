CREATE TABLE [gold].[fact_order_items] (
    [order_id]      VARCHAR (MAX)   NULL,
    [order_item_id] INT             NULL,
    [product_id]    VARCHAR (MAX)   NULL,
    [seller_id]     VARCHAR (MAX)   NULL,
    [price]         DECIMAL (10, 2) NULL,
    [freight_value] DECIMAL (10, 2) NULL,
    [line_total]    DECIMAL (11, 2) NULL
);


GO