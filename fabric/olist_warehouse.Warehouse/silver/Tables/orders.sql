CREATE TABLE [silver].[orders] (
    [order_id]              VARCHAR (MAX) NULL,
    [customer_id]           VARCHAR (MAX) NULL,
    [status]                VARCHAR (MAX) NULL,
    [final_status]          VARCHAR (MAX) NULL,
    [created_at]            DATETIME2 (6) NULL,
    [updated_at]            DATETIME2 (6) NULL,
    [approved_at]           DATETIME2 (6) NULL,
    [shipped_at]            DATETIME2 (6) NULL,
    [delivered_at]          DATETIME2 (6) NULL,
    [estimated_delivery_at] DATETIME2 (6) NULL,
    [load_date]             DATE          NULL,
    [ingestion_timestamp]   DATETIME2 (6) NULL
);


GO