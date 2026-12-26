CREATE TABLE [silver].[order_payments] (
    [order_id]             VARCHAR (MAX)   NULL,
    [payment_sequential]   INT             NULL,
    [payment_type]         VARCHAR (MAX)   NULL,
    [payment_installments] INT             NULL,
    [payment_value]        DECIMAL (10, 2) NULL,
    [created_at]           DATETIME2 (6)   NULL,
    [updated_at]           DATETIME2 (6)   NULL,
    [load_date]            DATE            NULL,
    [ingestion_timestamp]  DATETIME2 (6)   NULL
);


GO