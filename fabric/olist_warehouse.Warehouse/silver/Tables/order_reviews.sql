CREATE TABLE [silver].[order_reviews] (
    [review_id]           VARCHAR (MAX) NULL,
    [order_id]            VARCHAR (MAX) NULL,
    [review_score]        INT           NULL,
    [comment_title]       VARCHAR (MAX) NULL,
    [comment_message]     VARCHAR (MAX) NULL,
    [created_at]          DATETIME2 (6) NULL,
    [updated_at]          DATETIME2 (6) NULL,
    [answered_at]         DATETIME2 (6) NULL,
    [load_date]           DATE          NULL,
    [ingestion_timestamp] DATETIME2 (6) NULL
);


GO