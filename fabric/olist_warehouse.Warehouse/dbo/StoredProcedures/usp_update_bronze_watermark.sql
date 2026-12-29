CREATE PROCEDURE dbo.usp_update_bronze_watermark
    @load_date VARCHAR(10)
AS
BEGIN
    UPDATE dbo.pipeline_control
    SET last_successful_fabric_load_date = @load_date
    WHERE pipeline_name = 'olist_ingest';
END;

GO