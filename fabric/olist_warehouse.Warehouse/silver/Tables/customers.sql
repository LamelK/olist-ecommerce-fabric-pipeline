CREATE TABLE [silver].[customers] (
    [customer_id]         VARCHAR (MAX) NULL,
    [customer_unique_id]  VARCHAR (MAX) NULL,
    [zip_code_prefix]     VARCHAR (MAX) NULL,
    [city]                VARCHAR (MAX) NULL,
    [state]               VARCHAR (MAX) NULL,
    [created_at]          DATETIME2 (6) NULL,
    [updated_at]          DATETIME2 (6) NULL,
    [load_date]           DATE          NULL,
    [ingestion_timestamp] DATETIME2 (6) NULL
);


GO