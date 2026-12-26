# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "119ebdc1-e02a-49e5-bdf3-ce47279b8972",
# META       "default_lakehouse_name": "olist_lakehouse",
# META       "default_lakehouse_workspace_id": "9f597cc5-41d1-47b7-9c37-02c453af7b0b",
# META       "known_lakehouses": [
# META         {
# META           "id": "119ebdc1-e02a-49e5-bdf3-ce47279b8972"
# META         }
# META       ]
# META     },
# META     "warehouse": {
# META       "known_warehouses": []
# META     }
# META   }
# META }

# MARKDOWN ********************

# 
# # Bronze Ingestion Notebook
# 
# ## Purpose
# 
# Loads monthly Parquet files from the Bronze landing area into registered Delta tables in the Microsoft Fabric Lakehouse.
# 
# The notebook implements batch-based ingestion, using Delta MERGE and a control table to manage processing and prevent duplicate records.
# 
# ## Processing Workflow
# 
# 1. **Discover batches** – Identifies available monthly `load_date` folders under `Files/bronze/`.
# 2. **Validate batches** – Ensures all eight source table folders are present before processing.
# 3. **Check processing history** – Reads `control.bronze_batches` to identify previously completed table/month combinations.
# 4. **Ingest data** – Reads Parquet files and writes them into `bronze` Delta tables.
# 5. **Handle duplicates** – Uses insert-only Delta MERGE with each table's natural key and `load_date` as the composite merge key.
# 6. **Track processing** – Records successful ingestion metadata, including table name, load date, row count, status and processing timestamp.
# 
# ## Lakehouse Structure
# 
# **Bronze schema**
# - orders
# - order_items
# - order_payments
# - order_reviews
# - customers
# - sellers
# - products
# - category_translations
# 
# **Control schema**
# - bronze_batches
# 
# ## Ingestion Strategy
# 
# Bronze retains monthly snapshots of source records, partitioned by `load_date`.
# 
# The composite merge key consists of the table's natural key and `load_date`. This allows the same source record to exist across multiple monthly snapshots while preventing duplicate records within the same snapshot.
# 
# The insert-only MERGE strategy preserves previously ingested records without overwriting historical versions.
# 
# ## Reprocessing
# 
# Successfully processed table/month combinations are skipped on subsequent runs using the control table.
# 
# If Bronze ingestion succeeds but control metadata recording fails, the batch can be retried. The insert-only MERGE helps prevent duplicate records during that retry.
# 
# ## Output
# 
# Monthly Parquet source files are registered as partitioned Bronze Delta tables, ready for downstream Silver transformations.
# 


# CELL ********************


from delta.tables import DeltaTable
from pyspark.sql import functions as F


# =============================================================================
# CONFIGURATION
# =============================================================================

# Root directory containing the monthly Bronze Parquet files.
#
# Expected folder structure:
#
# Files/
#   bronze/
#     load_date=2017-06-30/
#       orders/
#       order_items/
#       order_payments/
#       order_reviews/
#       customers/
#       sellers/
#       products/
#       category_translations/
#     load_date=2017-07-31/
#       ...
#
# Each load_date folder represents a monthly source snapshot.
BRONZE_ROOT = "Files/bronze"


# Delta control table used to track successfully processed batches.
#
# Each row represents one table processed for one monthly load_date.
# This allows the notebook to identify previously completed work and
# avoid unnecessarily processing the same table/month combination again.
CONTROL_TABLE = "control.bronze_batches"


# Define the natural key for each source table.
#
# Natural keys uniquely identify records in their respective source tables.
# During the MERGE operation, load_date is added to these keys.
#
# The resulting composite merge key is:
#
#     Natural key + load_date
#
# This allows Bronze to retain different monthly versions of the same
# source record without overwriting earlier monthly snapshots.
#
# Example:
#     (order_id=A001, load_date=2017-07-31)
#     (order_id=A001, load_date=2017-08-31)
#
# These are treated as two separate Bronze records.
TABLES = {
    "orders":                 {"keys": ["order_id"]},
    "order_items":            {"keys": ["order_id", "order_item_id"]},
    "order_payments":         {"keys": ["order_id", "payment_sequential"]},
    "order_reviews":          {"keys": ["review_id", "order_id"]},
    "customers":              {"keys": ["customer_id"]},
    "sellers":                {"keys": ["seller_id"]},
    "products":               {"keys": ["product_id"]},
    "category_translations":  {"keys": ["category_name"]},
}


# Create the two schemas if they do not already exist.
#
# bronze:
#   Contains the ingested Bronze Delta tables.
#
# control:
#   Contains operational metadata used to track ingestion processing.
#
# IF NOT EXISTS prevents errors when the schemas already exist.
spark.sql("CREATE SCHEMA IF NOT EXISTS bronze")
spark.sql("CREATE SCHEMA IF NOT EXISTS control")


# =============================================================================
# FUNCTION 1: DISCOVER AVAILABLE MONTHLY BATCHES
# =============================================================================

def list_batches():
    """
    Discover all available monthly Bronze batch folders.

    The function:
      1. Lists the folders under Files/bronze.
      2. Selects folders beginning with 'load_date='.
      3. Extracts the date portion from each folder name.
      4. Sorts the dates chronologically, oldest first.

    Returns:
        A sorted list of available monthly batch dates.

    Example:
        [
            '2017-06-30',
            '2017-07-31',
            '2017-08-31'
        ]

    This allows the notebook to process historical batches in chronological
    order rather than relying on the order in which folders are returned.
    """
    return sorted(
        f.name.split("=")[1]
        for f in notebookutils.fs.ls(BRONZE_ROOT)
        if f.name.startswith("load_date=")
    )


# =============================================================================
# FUNCTION 2: VALIDATE BATCH COMPLETENESS
# =============================================================================

def is_complete(batch):
    """
    Check whether a monthly batch contains all required source tables.

    A batch is considered complete only when a folder exists for every
    table defined in TABLES.

    Example:
        load_date=2017-07-31/
            orders/
            order_items/
            order_payments/
            order_reviews/
            customers/
            sellers/
            products/
            category_translations/

    If even one required table folder is missing, the batch is not processed.

    This prevents ingestion from starting against a partially delivered
    monthly batch.

    Args:
        batch: Monthly load_date string.

    Returns:
        True  - All required table folders exist.
        False - At least one required table folder is missing.
    """
    return all(
        notebookutils.fs.exists(f"{BRONZE_ROOT}/load_date={batch}/{table}")
        for table in TABLES
    )


# =============================================================================
# FUNCTION 3: IDENTIFY PREVIOUSLY PROCESSED TABLE/MONTH COMBINATIONS
# =============================================================================

def read_processed_batches():
    """
    Retrieve the table/month combinations already marked as successful.

    The control table acts as an ingestion processing ledger.

    Each successful combination is identified by:
        (table_name, load_date)

    Example:
        ('orders', '2017-06-30')
        ('customers', '2017-06-30')
        ('orders', '2017-07-31')

    Processing logic:
      1. Check whether the control table exists.
      2. If it does not exist, return an empty set.
      3. If it exists, retrieve the table_name and load_date columns.
      4. Convert the results into a Python set for efficient membership
         checks during batch processing.

    Returns:
        A set of successfully processed (table_name, load_date) pairs.

    This allows individual tables to be skipped without skipping an
    entire monthly batch.
    """
    if not spark.catalog.tableExists(CONTROL_TABLE):
        return set()

    rows = spark.table(CONTROL_TABLE).select("table_name", "load_date").collect()

    return {
        (r.table_name, str(r.load_date))
        for r in rows
    }


# =============================================================================
# FUNCTION 4: INGEST ONE TABLE FOR ONE MONTHLY BATCH
# =============================================================================

def merge_batch(table, keys, batch):
    """
    Ingest one table's Parquet data into its corresponding Bronze Delta table.

    The function implements an insert-only MERGE strategy.

    Processing steps:

    1. READ SOURCE DATA
       Read the selected table's Parquet files from its monthly batch folder.

    2. ADD LOAD DATE
       Add load_date to every record.
       This identifies the monthly source snapshot from which the record
       originated.

    3. DEFINE THE TARGET
       The destination is bronze.<table>.

    4. BUILD THE COMPOSITE MERGE KEY
       Combine the table's natural key with load_date.

       Example for orders:
           order_id + load_date

    5. INITIAL TABLE CREATION
       If the Bronze Delta table does not exist:
           - Write the incoming DataFrame.
           - Use Delta format.
           - Partition the table by load_date.
           - Register the table in the Lakehouse catalog.

    6. SUBSEQUENT BATCH INGESTION
       If the target table already exists:
           - Match incoming records against existing records using
             the composite merge key.
           - Insert records that do not already exist.
           - Leave matched records unchanged.

       No matched-update operation is performed.

    IMPORTANT:
       Because load_date is part of the merge key, the same natural record
       appearing in a later monthly snapshot is treated as a new historical
       version and inserted into Bronze.

       Earlier monthly snapshots remain intact.

    Args:
        table: Source table name.
        keys: Natural key columns for that table.
        batch: Monthly load_date being processed.

    Returns:
        Number of rows in the incoming DataFrame.

    Note:
        The returned count represents incoming source rows, not necessarily
        the number of rows newly inserted by the MERGE.
    """

    # Read the monthly Parquet source files for the selected table.
    df = spark.read.parquet(
        f"{BRONZE_ROOT}/load_date={batch}/{table}"
    )

    # Attach the monthly cutoff date to every incoming record.
    # This becomes part of the composite merge key and identifies
    # the snapshot from which the record originated.
    df = df.withColumn("load_date", F.to_date(F.lit(batch)))

    # Define the destination Bronze Delta table.
    name = f"bronze.{table}"

    # Construct the composite merge key:
    # Natural key columns + load_date.
    merge_keys = keys + ["load_date"]

    # -------------------------------------------------------------------------
    # FIRST LOAD: CREATE THE BRONZE DELTA TABLE
    # -------------------------------------------------------------------------

    if not spark.catalog.tableExists(name):

        # Create the Delta table from the incoming DataFrame.
        #
        # Partition by load_date so records are physically organised
        # according to their monthly snapshot.
        #
        # Overwrite mode is used here because this is the initial
        # table-creation branch, where the target table does not exist.
        df.write.mode("overwrite").format("delta") \
          .partitionBy("load_date") \
          .saveAsTable(name)

    # -------------------------------------------------------------------------
    # SUBSEQUENT LOADS: INSERT NEW MONTHLY RECORDS
    # -------------------------------------------------------------------------

    else:

        # Build the MERGE matching condition dynamically using the
        # natural key and load_date.
        #
        # Example:
        # t.order_id = s.order_id
        # AND t.load_date = s.load_date
        condition = " AND ".join(
            f"t.{k} = s.{k}" for k in merge_keys
        )

        # Perform an insert-only Delta MERGE.
        #
        # WHEN NOT MATCHED:
        #     Insert the incoming record.
        #
        # WHEN MATCHED:
        #     Do nothing.
        #
        # This preserves previously ingested monthly snapshots and
        # prevents duplicate records for the same composite key.
        DeltaTable.forName(spark, name).alias("t") \
            .merge(df.alias("s"), condition) \
            .whenNotMatchedInsertAll() \
            .execute()

    # Return the number of rows read from the incoming source DataFrame.
    return df.count()


# =============================================================================
# FUNCTION 5: RECORD SUCCESSFUL INGESTION IN THE CONTROL TABLE
# =============================================================================

def record_success(table, batch, row_count):
    """
    Record a successful table/month ingestion in the control Delta table.

    The control table maintains an operational record of completed
    ingestion work.

    Each entry contains:
        table_name  - Name of the ingested Bronze table.
        load_date   - Monthly source snapshot date.
        row_count   - Number of incoming source rows.
        status      - Processing status ('success').
        processed_at - Timestamp when success was recorded.

    Processing logic:

    1. CREATE CONTROL RECORD
       Build a one-row DataFrame containing the processing metadata.

    2. ADD METADATA
       Convert load_date into a date column.
       Set status to 'success'.
       Capture the current processing timestamp.

    3. INITIAL CONTROL TABLE CREATION
       If the control table does not exist, create it as a Delta table.

    4. SUBSEQUENT CONTROL UPDATES
       If the control table exists, perform a MERGE using:
           table_name + load_date

       If a matching control record exists:
           Update its status, processing timestamp and row count.

       If no matching control record exists:
           Insert a new control record.

    This ensures that the control table maintains one logical
    processing record for each table/month combination.
    """

    # Create a single-row DataFrame containing the ingestion metadata.
    row = spark.createDataFrame(
        [(table, batch, row_count)],
        ["table_name", "load_date", "row_count"],
    ).withColumn("load_date", F.to_date("load_date")) \
     .withColumn("status", F.lit("success")) \
     .withColumn("processed_at", F.current_timestamp())

    # Create the control Delta table on its first successful record.
    if not spark.catalog.tableExists(CONTROL_TABLE):

        row.write.mode("overwrite").format("delta").saveAsTable(CONTROL_TABLE)
        return

    # Update or insert the processing record using the table/month key.
    #
    # Matched:
    #     Refresh the processing metadata.
    #
    # Not matched:
    #     Create a new processing record.
    DeltaTable.forName(spark, CONTROL_TABLE).alias("t") \
        .merge(
            row.alias("s"),
            "t.table_name = s.table_name AND t.load_date = s.load_date"
        ) \
        .whenMatchedUpdate(set={
            "status": "s.status",
            "processed_at": "s.processed_at",
            "row_count": "s.row_count",
        }) \
        .whenNotMatchedInsertAll() \
        .execute()


# =============================================================================
# MAIN EXECUTION: DISCOVER, VALIDATE AND PROCESS MONTHLY BATCHES
# =============================================================================

# STEP 1: Retrieve all previously successful table/month combinations.
#
# This set is used to identify work that has already been completed.
processed = read_processed_batches()


# STEP 2: Discover available monthly batches and retain only complete ones.
#
# Incomplete batches are excluded from processing until all required
# source table folders are available.
pending = [
    b for b in list_batches()
    if is_complete(b)
]


# STEP 3: Process pending monthly batches in chronological order.
#
# For each monthly batch:
#     Iterate through all configured source tables.
#
#     If a table/month combination has already been processed:
#         Skip it.
#
#     Otherwise:
#         Ingest its Parquet data into the Bronze Delta table.
#         Record successful completion in the control table.
#         Print the processing result.
#
# The control record is written only after the corresponding
# Bronze ingestion operation completes successfully.

for batch in pending:

    for table, config in TABLES.items():

        # Skip table/month combinations already marked as successful.
        if (table, batch) in processed:
            print(f"skip   {batch} {table} (already processed)")
            continue

        # Ingest the monthly Parquet data into the Bronze Delta table.
        rows = merge_batch(table, config["keys"], batch)

        # Record successful completion in the ingestion control table.
        record_success(table, batch, rows)

        # Display the ingestion result.
        print(f"done   {batch} {table}: {rows} rows")


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import json

# Load one monthly IPCA batch into Bronze
def merge_ipca_batch(batch):
    path = f"{BRONZE_ROOT}/load_date={batch}/ipca.json"
    text = notebookutils.fs.head(path, 2_000_000)
    payload = json.loads(text)

    # Extract monthly IPCA values
    serie = payload[0]["resultados"][0]["series"][0]["serie"]
    rows = [
        (f"{period[:4]}-{period[4:6]}", float(value))
        for period, value in serie.items()
    ]

    # Create DataFrame with load date
    df = (
        spark.createDataFrame(rows, ["month", "ipca_index"])
        .withColumn("ipca_index", F.col("ipca_index").cast("decimal(18,6)"))
        .withColumn("load_date", F.to_date(F.lit(batch)))
    )

    name = "bronze.ipca"
    merge_keys = ["month", "load_date"]

    # Create table if it doesn't exist
    if not spark.catalog.tableExists(name):
        df.write.mode("overwrite").format("delta") \
          .partitionBy("load_date") \
          .saveAsTable(name)
    else:
        # Insert rows that don't already exist
        condition = " AND ".join(f"t.{k} = s.{k}" for k in merge_keys)
        DeltaTable.forName(spark, name).alias("t") \
            .merge(df.alias("s"), condition) \
            .whenNotMatchedInsertAll() \
            .execute()

    return df.count()


# Get previously processed batches
processed = read_processed_batches()

# Process available monthly batches
for batch in list_batches():

    # Skip previously processed batches
    if ("ipca", batch) in processed:
        print(f"skip   {batch} ipca (already processed)")
        continue

    # Skip batches without a JSON file
    path = f"{BRONZE_ROOT}/load_date={batch}/ipca.json"
    if not notebookutils.fs.exists(path):
        print(f"missing {batch} ipca.json")
        continue

    # Load data and record successful processing
    rows = merge_ipca_batch(batch)
    record_success("ipca", batch, rows)
    print(f"done   {batch} ipca: {rows} rows")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
