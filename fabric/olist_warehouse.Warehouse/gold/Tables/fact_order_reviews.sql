CREATE TABLE [gold].[fact_order_reviews] (
    [review_id]       VARCHAR (MAX) NULL,
    [order_id]        VARCHAR (MAX) NULL,
    [review_score]    INT           NULL,
    [comment_title]   VARCHAR (MAX) NULL,
    [comment_message] VARCHAR (MAX) NULL,
    [answered_at]     DATETIME2 (6) NULL
);


GO