CREATE TABLE [silver].[products] (
    [product_id]            VARCHAR (MAX) NULL,
    [category_name]         VARCHAR (MAX) NULL,
    [category_name_english] VARCHAR (MAX) NULL,
    [name_length]           INT           NULL,
    [description_length]    INT           NULL,
    [photos_qty]            INT           NULL,
    [weight_g]              INT           NULL,
    [length_cm]             INT           NULL,
    [height_cm]             INT           NULL,
    [width_cm]              INT           NULL,
    [created_at]            DATETIME2 (6) NULL,
    [updated_at]            DATETIME2 (6) NULL,
    [load_date]             DATE          NULL,
    [ingestion_timestamp]   DATETIME2 (6) NULL
);


GO