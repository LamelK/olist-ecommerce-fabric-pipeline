CREATE TABLE [silver].[ipca] (
    [month]               VARCHAR (MAX)   NULL,
    [ipca_index]          DECIMAL (18, 6) NULL,
    [load_date]           DATE            NULL,
    [ingestion_timestamp] DATETIME2 (6)   NULL
);


GO