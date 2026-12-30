# Olist E-Commerce Data Pipeline on Microsoft Fabric

An end-to-end data engineering project that turns the Olist Brazilian e-commerce dataset into an analytics pipeline on Microsoft Fabric.

The purpose of this project is to **reinforce data engineering concepts** and **sharpen my Microsoft Fabric skills** by building a realistic pipeline from source to report. It is a learning and portfolio project, not a production system, but it follows patterns used in real data platforms: simulated source data, incremental ingestion, medallion layers, watermarks, data quality tests, dimensional modelling, orchestration and reporting.

---

## Table of contents

1. [Purpose and learning goals](#1-purpose-and-learning-goals)
2. [Business context](#2-business-context)
3. [Architecture at a glance](#3-architecture-at-a-glance)
4. [Repository structure](#4-repository-structure)
5. [How the source was simulated](#5-how-the-source-was-simulated)
6. [Watermarks and control tables first](#6-watermarks-and-control-tables-first)
7. [Ingestion from A to Z](#7-ingestion-from-a-to-z)
8. [dbt build: Silver and Gold](#8-dbt-build-silver-and-gold)
9. [Data model, schemas and ERD](#9-data-model-schemas-and-erd)
10. [Power BI report design](#10-power-bi-report-design)
11. [Month-by-month report evolution](#11-month-by-month-report-evolution)
12. [Validation and test evidence](#12-validation-and-test-evidence)
13. [Lessons learned and engineering decisions](#13-lessons-learned-and-engineering-decisions)
14. [Improvements and roadmap](#14-improvements-and-roadmap)
15. [Data sources and attribution](#15-data-sources-and-attribution)

---

## 1. Purpose and learning goals

This project was built to learn by doing. The main goals were:

- Understand how a real data pipeline is built from point A to point Z.
- Practise batch ingestion, raw history and incremental processing.
- Learn how watermarks and control tables make a pipeline safe to rerun.
- Build a medallion architecture: Bronze, Silver and Gold.
- Use Microsoft Fabric Lakehouse, Data Factory pipelines, Notebooks, Warehouse, dbt and Power BI together.
- Apply dimensional modelling: facts, dimensions, grain and star schema.
- Add data quality tests instead of trusting the data blindly.
- Practise documenting architecture, trade-offs, validation and improvements.
- Prepare for production topics such as Git integration, CI/CD, monitoring and security.

Microsoft Fabric concepts used:

| Fabric concept | How it was used here |
|---|---|
| Lakehouse | `olist_lakehouse` stores raw Bronze files and Bronze Delta tables |
| Data Factory pipeline | `pl_olist_ingest` orchestrates ingestion and calls the dbt build pipeline |
| Notebook | `nb_fetchipca`, `nb_parquet_to_delta_tables` and `nb_run_dbt_models` |
| Warehouse | `olist_warehouse` stores Silver and Gold tables, plus `dbo.pipeline_control` and the `dbo.usp_update_bronze_watermark` stored procedure |
| dbt | 9 Silver models, 9 Gold models and 33 tests build and test both layers |
| Power BI | PBIP report with a DirectQuery semantic model over Gold |
| Stored procedure | `dbo.usp_update_bronze_watermark` in `olist_warehouse` runs the watermark `UPDATE`, called by the pipeline's Stored procedure activity |
| Git and GitHub | Code and report definitions are version controlled |

---

## 2. Business context

**Olist** is a Brazilian online shopping mall. Independent shops (sellers) sell products to customers through the Olist marketplace. The public dataset covers orders, order items, payments, reviews, customers, sellers, products and product category translations from September 2016 to October 2018, with about 99,000 orders.

The business questions behind the report are:

- How is revenue changing over time?
- Which states generate the most revenue?
- Who are the top customers by revenue?
- How many orders are placed and what is their status?
- What is the average order value and average delivery time?
- How many real customers do we have and what is revenue per customer?
- What does inflation (IPCA) look like over the same period?

The dataset is a static historical export. That creates the main data engineering problem: a real marketplace database changes over time, but a CSV export only shows one final state. To make the project realistic, the source was **simulated as a month-by-month operational database** before it entered Fabric.

---

## 3. Architecture at a glance

```mermaid
flowchart TB
    subgraph AZ["Azure"]
        BLOB["Azure Blob Storage<br/>olistdata / olist-raw<br/>Olist CSV files"]
        PY["PC Python script<br/>olist_operations/run_batch_load.py"]
        PG["Azure Database for PostgreSQL<br/>olist-source-db<br/>schema: olist"]
        BLOB --> PY --> PG
    end

    subgraph FAB["Microsoft Fabric workspace: olist-ecommerce-pipeline"]
        PIPE["Data Factory pipeline<br/>pl_olist_ingest"]
        FILES["Lakehouse Files/bronze<br/>Parquet files + ipca.json"]
        BRONZE["Lakehouse Delta tables<br/>bronze.* + control.bronze_batches"]
        DBT["Child pipeline pl_olist_dbt_build<br/>dbt build"]
        WH["Warehouse olist_warehouse<br/>silver.* and gold.*"]
        CTRL["Warehouse dbo.pipeline_control + dbo.usp_update_bronze_watermark"]
        REPORT["Power BI PBIP report<br/>DirectQuery over gold.*"]
        PIPE --> FILES --> BRONZE
        PIPE --> CTRL
        BRONZE --> DBT --> WH --> REPORT
    end

    IBGE["IBGE SIDRA API<br/>IPCA inflation index"]
    PG --> PIPE
    IBGE --> FILES
```

| Component | Role |
|---|---|
| Azure Blob Storage | Stores the original Olist CSV files in container `olist-raw` |
| `olist_operations/run_batch_load.py` | Runs on the PC and rebuilds the simulated source database one month at a time |
| Azure Database for PostgreSQL | `olist-source-db`, the simulated operational source in schema `olist` |
| `pl_olist_ingest` | Main Fabric pipeline: checks control tables, copies new data to Bronze files, turns files into Delta tables, updates the watermark and calls dbt |
| `olist_lakehouse` | Stores Bronze files in `Files/bronze` and Bronze Delta tables in schema `bronze` |
| `pl_olist_dbt_build` | Child pipeline that runs `dbt build` to create Silver and Gold |
| `olist_warehouse` | Fabric Warehouse with `silver` and `gold` schemas, `dbo.pipeline_control` and the `dbo.usp_update_bronze_watermark` stored procedure |
| Power BI PBIP | Report and semantic model over the Gold star schema |
| IBGE IPCA API | Extra source that fetches Brazil's monthly inflation index |

![Fabric workspace items](docs/images/fabric-workspace.png)

Secrets are never committed. They live in `.env` at the project root, which is gitignored.

---

## 4. Repository structure

```text
olist-ecommerce-fabric-pipeline/
|-- dbt_project.yml                 # dbt project config at repo root (required by Fabric dbt jobs)
|-- dbt/
|   |-- README.md
|   |-- macros/
|   |   `-- generate_schema_name.sql
|   `-- models/
|       |-- sources/bronze.yml      # Bronze tables in olist_lakehouse as dbt sources
|       |-- silver/                 # 9 incremental cleaning models + silver.yml tests
|       `-- gold/                   # 9 Gold models (dims and facts) + gold.yml tests
|-- olist_operations/               # simulated external source engine
|   |-- README.md
|   |-- run_batch_load.py           # CSV from Azure Blob -> Azure PostgreSQL, month by month
|   |-- upload_csvs.py              # offline helper for local blob folder
|   `-- requirements.txt
|-- powerbi/
|   |-- README.md
|   |-- OlistSales.pbip             # Power BI Project entry point
|   |-- OlistSales.Report/          # enhanced PBIR report definitions
|   `-- OlistSales.SemanticModel/   # TMDL semantic model, DirectQuery over Gold
|-- docs/
|   |-- local-db-schema.md          # source database schema, ERD and grain notes
|   |-- progress-notes.md           # working log and decisions
|   |-- working-preferences.md      # project working rules
|   |-- source-matching-validation.md
|   `-- images/                     # screenshots used in this README
|-- .gitignore
`-- README.md
```

Local only and gitignored: `.env`, `data/` (local SQLite and local blob copy), `olist__data/` (raw CSV files), Power BI `.pbi/` caches, `*.abf` and `DAXQueries/`.

The old Azure Function leftovers, unused VS Code Function tasks and the unused `fabric/` placeholder folder were removed during final cleanup.

---

## 5. How the source was simulated

Olist is a static export, so the project first built a **simulated operational database** on Azure PostgreSQL. The code is in [`olist_operations/`](olist_operations/README.md).

```text
Azure Blob "olist-raw" (Olist CSVs)
        |
        v
olist_operations/run_batch_load.py   (run from PC, one cutoff at a time)
        |
        v
Azure PostgreSQL "olist-source-db"   (current state only, schema olist)
```

### 5.1 Monthly as-of snapshots

A real shop database changes day by day. Olist is a static file, so the simulation moves in **monthly steps**. Each run rebuilds the marketplace as it would have looked at the end of a cutoff date, using only real timestamps from the data.

- An order exists at cutoff date `D` if `order_purchase_timestamp <= D`.
- The simulated status follows the milestone hierarchy: **delivered** then **shipped** then **approved** then **created**.
- `created_at` is the original purchase timestamp.
- `updated_at` is the latest real milestone timestamp observed at `D`.
- Newly visible orders are inserted. Existing orders are updated only when their reconstructed state changed.
- `final_status` keeps the original Olist outcome, including `canceled` and `unavailable`, because those have no real cancellation timestamp.
- Re-running the same cutoff writes 0 rows, so the load is idempotent.

The same 9 tables exist in the source schema `olist`: 8 operational tables plus the audit table `load_runs`. See [docs/local-db-schema.md](docs/local-db-schema.md) for the source ERD and column types.

### 5.2 Measured source loads

Every run inserts one audit row in `olist.load_runs` with the cutoff, run type, counts and status. The Fabric pipeline reads the latest successful cutoff from this table.

| # | Cutoff | Type | Orders visible at cutoff | Orders inserted | Orders updated |
|---|---|---|---:|---:|---:|
| 1 | 2017-06-30 | baseline | 14,940 | 14,940 | 0 |
| 2 | 2017-07-31 | monthly | 18,966 | 4,026 | 1,053 |
| 3 | 2017-08-31 | monthly | 23,297 | 4,331 | 1,466 |
| 4 | 2017-09-30 | monthly | 27,582 | 4,285 | 1,390 |
| 5 | 2017-10-31 | monthly | 32,213 | 4,631 | 1,575 |
| 6 | 2017-11-30 | monthly | 39,757 | 7,544 | 1,560 |
| 7 | 2017-12-31 | monthly | 45,430 | 5,673 | 4,019 |

The output from the later monthly source loads:

**2017-10-31**

![Source load 2017-10-31](docs/images/source-load-2017-10-31.png)

**2017-11-30**

![Source load 2017-11-30](docs/images/source-load-2017-11-30.png)

**2017-12-31**

![Source load 2017-12-31](docs/images/source-load-2017-12-31.png)

Growth in visible orders matches the monthly source loads: 14,940 at baseline, 27,582 at September, 32,213 at October, 39,757 at November and 45,430 at December.

The source audit log `olist.load_runs` records every run. It shows the baseline and monthly loads all finishing with `run_status = success`, including the load for `2018-01-31` (run 8).

![Source load audit log](docs/images/load-runs.png)

Without `PG*` settings the script writes to local SQLite `data/local_operational.db`. With `.env` pointing at Azure PostgreSQL it writes to `olist-source-db`.

---

## 6. Watermarks and control tables first

Before walking through the pipeline, it helps to understand the three control records it reads and writes. They are separate on purpose.

| Control | Location | Purpose |
|---|---|---|
| `dbo.pipeline_control` | Fabric Warehouse | Main Bronze extraction watermark. One row for `olist_ingest` with `last_successful_fabric_load_date`. It means the last month fully landed in Bronze. Updated by the stored procedure `dbo.usp_update_bronze_watermark` |
| `olist.load_runs` | Azure PostgreSQL | Audit of every simulated source load. Holds the source cutoff for each run and whether it succeeded. This is the source side of the comparison |
| `control.bronze_batches` | `olist_lakehouse` | Batch bookkeeping for the raw-file-to-Delta step. One row per table and load date with row count and status. Not read by dbt or Power BI |
| Silver self-watermark | Each `silver.<table>` | Each Silver model reads `MAX(load_date)` from its own target table and only processes newer Bronze partitions |
| Gold | None by date | Gold reads Silver and MERGEs all rows by key on each dbt run. `dim_date` is rebuilt as a table |

### 6.1 How the source cutoff is compared with the watermark

The pipeline compares two dates before it copies any table:

- `LookupControl` reads the Warehouse watermark `last_successful_fabric_load_date` (call it `W`).
- `LookupSourceCutoff` reads the latest successful source cutoff from `olist.load_runs` (call it `S`).
- Inside the per-table loop, `CheckNewMonth` evaluates `S > W`.

If `S > W`, the source has a newer month than Bronze. For each table, `CopyTable` extracts only the rows changed in the new month window:

```text
updated_at >= W + 1 day
updated_at <  S + 1 day
```

That means each table ingestion is driven by the same pair of dates: previous Warehouse watermark `W` and new source cutoff `S`. If `S` is not greater than `W`, nothing is copied. Once Bronze Delta tables succeed, `W` is updated to `S`, so the next run starts from the new month.

`control.bronze_batches` does not decide extraction. It records what the Parquet-to-Delta notebook already merged, one row per table and `load_date`, with `row_count` and `status`. This keeps the raw-file-to-Delta step idempotent and auditable.

Example main control table:

![Warehouse pipeline control](docs/images/warehouse-pipeline-control.png)

During development the pipeline was reset and replayed from scratch. This required clearing source tables, Bronze files and Delta tables, Bronze batch markers, Silver and Gold tables, and resetting the main watermark to `1900-01-01`.

![Reset watermark](docs/images/reset-watermark.png)

Why this separation matters:

- The pipeline is rerunnable. A failure does not silently skip a month.
- Bronze keeps history. Even though the PostgreSQL source overwrites rows, each monthly Bronze partition preserves what was extracted that month.
- Silver is incremental without a shared task log because each table tracks its own last `load_date`.
- Only Bronze uses `dbo.pipeline_control`. Silver uses its own target tables, and Gold does not use a date watermark.
- Separate control tables can be reset independently, which is useful when rebuilding only part of the pipeline.

---

## 7. Ingestion from A to Z

The main Fabric pipeline is `pl_olist_ingest` in workspace `olist-ecommerce-pipeline`.

![Fabric pipeline overview](docs/images/fabric-pipeline-overview.png)

### 7.1 Step by step

```mermaid
flowchart LR
    A["LookupControl<br/>read last_successful_fabric_load_date<br/>from dbo.pipeline_control"] --> B["LookupSourceCutoff<br/>read latest successful cutoff<br/>from olist.load_runs"]
    B --> C["ForEachTable<br/>loop over source tables"]
    C --> D{"CheckNewMonth<br/>source_load_date > watermark?"}
    D -- "Yes" --> E["CopyTable<br/>PostgreSQL rows for new month<br/>to Parquet files"]
    B --> F["CopyCategoryTranslations<br/>small lookup copied in full to Parquet"]
    B --> G["FetchInflationIndex notebook<br/>IBGE SIDRA API -> ipca.json"]
    E --> H["CreateBronzeDeltaTables notebook<br/>Parquet and JSON -> bronze Delta tables<br/>update control.bronze_batches"]
    F --> H
    G --> H
    H --> I["Stored procedure: UpdateBronzeWatermarkSP<br/>EXEC dbo.usp_update_bronze_watermark"]
    I --> J["Invoke Pipeline: pl_olist_dbt_build<br/>dbt build Silver then Gold"]
```

### 7.2 Lookups and watermark check

- `LookupControl` reads `dbo.pipeline_control.last_successful_fabric_load_date` from the Warehouse. This is the last month already loaded into Bronze.
- `LookupSourceCutoff` reads the latest successful cutoff from PostgreSQL `olist.load_runs`.
- `CheckNewMonth` compares them. If the source is newer than the watermark, copy activities run.

![Check new month condition](docs/images/check-new-month-condition.png)

### 7.3 Raw ingestion lands as Parquet files

For each source table, `CopyTable` reads rows from `olist.<table>` where `updated_at` falls inside the new month window:

```text
updated_at >= previous watermark + 1 day
updated_at <  source cutoff + 1 day
```

The query uses dynamic Fabric expressions from `LookupControl` and `LookupSourceCutoff`, so no dates are typed by hand.

![Copy table query](docs/images/copy-query-expression.png)

Copy activities do not write straight into final tables. They land raw **Parquet** files in the lakehouse:

```text
olist_lakehouse/Files/bronze/load_date=2017-06-30/orders/...
olist_lakehouse/Files/bronze/load_date=2017-06-30/order_items/...
...
olist_lakehouse/Files/bronze/load_date=2017-06-30/ipca.json
```

Each month gets its own `load_date=<cutoff>` folder. Parquet is columnar, compressed and fast to read. At this point the data is just files in OneLake.

### 7.4 Fetch IPCA from the second source

`nb_fetchipca` (`FetchInflationIndex`) is a Notebook activity in the same pipeline. It calls the IBGE SIDRA API (table 1737, variable 2266) for the cutoff month and writes `ipca.json` into the same Bronze load folder. This is the **multi-source feature**: the pipeline combines the simulated Olist source with an external official inflation source. No PostgreSQL replay is needed for IPCA because it does not depend on orders.

### 7.5 Parquet becomes Delta tables

`nb_parquet_to_delta_tables` (`CreateBronzeDeltaTables`) reads the raw Parquet files and `ipca.json`, then writes them into Delta tables in the lakehouse `bronze` schema:

```text
bronze.orders
bronze.order_items
bronze.order_payments
bronze.order_reviews
bronze.customers
bronze.sellers
bronze.products
bronze.category_translations
bronze.ipca
```

Delta adds a transaction log on top of Parquet. That gives reliable table writes, schema enforcement, time travel, partitions and MERGE support.

This notebook is where **PySpark** does its work. It is a Python notebook that uses the Spark and Delta APIs rather than collecting the data into Python:

- `spark.read.parquet(...)` reads each month's raw file folder into a Spark DataFrame.
- `pyspark.sql.functions` (`F`) performs the light shaping: `F.to_date(F.lit(batch))` adds the partition column `load_date`, `F.col(...).cast("decimal(18,6)")` types the IPCA index, and `F.current_timestamp()` stamps `processed_at`.
- `spark.catalog.tableExists(...)` checks whether a Bronze table already exists. The first run uses `df.write...format("delta").saveAsTable(...)` to create the table; later runs use `DeltaTable.forName(spark, name).alias("t").merge(df.alias("s"), condition)...execute()` to run an insert-only MERGE keyed on the table's natural key plus `load_date`, so earlier monthly snapshots are never overwritten.
- The same PySpark + Delta MERGE pattern writes `control.bronze_batches`: `spark.createDataFrame(...)` for the batch row, `spark.table(...)`/`spark.sql("CREATE SCHEMA IF NOT EXISTS ...")` for schema setup and lookups, and `DeltaTable.forName(...).merge(...)` for the control upsert.
- `notebookutils.fs.ls`, `notebookutils.fs.exists` and `notebookutils.fs.head` handle the file-landing side (discovering month folders, checking batch completeness, reading the `ipca.json` payload), and the batch loop then calls the PySpark functions above in chronological order.

![Lakehouse Bronze files and Delta tables](docs/images/lakehouse-bronze-files-and-tables.png)

The notebook also updates `control.bronze_batches`. Each row records one table for one load date with `row_count` and `status`. This makes the raw-file-to-Delta step idempotent and auditable: a batch that already has a successful row is not merged twice. It is bookkeeping for Bronze only. dbt and Power BI do not read it.

![Bronze batches control](docs/images/control-bronze-batches.png)

### 7.6 Update the watermark

After the Delta notebook succeeds, the `UpdateBronzeWatermarkSP` **Stored procedure** activity calls `dbo.usp_update_bronze_watermark` in the Warehouse. The procedure runs the watermark update:

```sql
CREATE PROCEDURE dbo.usp_update_bronze_watermark
    @load_date VARCHAR(10)
AS
BEGIN
    UPDATE dbo.pipeline_control
    SET last_successful_fabric_load_date = @load_date
    WHERE pipeline_name = 'olist_ingest';
END;
```

The activity passes `@load_date = @activity('LookupSourceCutoff').output.firstRow.source_load_date`. Keeping the `UPDATE` inside a stored procedure makes it a reusable Warehouse object with a typed parameter rather than inline SQL in the pipeline.

The watermark only moves after Bronze is safely written. If the notebook fails, the watermark stays on the old month and the pipeline can be retried.

### 7.7 Start the dbt build

At the end, `Invoke Pipeline` calls `pl_olist_dbt_build`. That pipeline runs `dbt build` against `olist_warehouse`, creating and testing both Silver and Gold. This means one trigger of `pl_olist_ingest` moves data from PostgreSQL to files, to Delta, to Silver and Gold, ready for Power BI.

An example successful dbt build from development, after Bronze visibility was fixed. This earlier run had 16 models and 29 tests, all 45 steps passed:

![dbt build summary](docs/images/dbt-build-summary.png)

The final project grew to 18 models, 33 data tests and 9 sources, 51 total build nodes.

### 7.8 dbt lineage

`dbt docs generate` produced the documentation site and lineage graph. Green nodes are Bronze sources, and blue nodes are Silver and Gold models. Every Bronze source feeds its Silver model, and Silver feeds the Gold dimensions and facts. `dim_date` has no Bronze source because it is generated from a date range.

![dbt model lineage](docs/images/dbt-lineage.png)

---

## 8. dbt build: Silver and Gold

The dbt project lives at the repo root because Fabric dbt jobs expect `dbt_project.yml` there. Model files are under `dbt/models`.

```text
dbt/models/sources/bronze.yml   -> Bronze Delta tables in olist_lakehouse
dbt/models/silver/*.sql         -> cleaned tables in olist_warehouse.silver
dbt/models/gold/*.sql           -> star schema in olist_warehouse.gold
dbt/models/silver/silver.yml    -> unique, not-null and relationship tests
dbt/models/gold/gold.yml        -> unique, not-null and relationship tests
```

### 8.1 What `dbt build` does

`dbt build` runs models and tests together. A model is built only if its upstream tests pass, so a failed test stops bad data from flowing downstream.

The final project has **9 Silver models and 9 Gold models**, plus **33 data tests**, for **51 total build nodes**.

Gold materialization:

- `dim_date` uses `materialized='table'`, so it is dropped and rebuilt every run from a generated date range.
- All other Gold models are incremental with `unique_key` and use MERGE to upsert.
- Gold models currently read all of Silver on each run. They do not filter by a date watermark yet. This is simple and safe for MVP scale, but it is listed as an improvement for larger data.

Silver materialization:

- All Silver models are incremental with a `unique_key` and T-SQL MERGE.
- Each model deduplicates the source using `ROW_NUMBER() OVER (PARTITION BY key ORDER BY load_date DESC)` and keeps the latest version.
- Each model adds `ingestion_timestamp` and keeps `load_date`.
- Each model filters new partitions with:

```sql
AND load_date > (SELECT COALESCE(MAX(load_date), '1900-01-01') FROM {{ this }})
```

When Bronze was missing, `dbt build` created only `gold.dim_date`, because `dim_date` has no Bronze dependency. All Silver models failed with `Invalid object name 'olist_lakehouse.bronze.<table>'`. This was a useful debugging moment: the pipeline showed green while the notebook returned `success: False`. After confirming Bronze tables were visible to the Warehouse, rerunning `pl_olist_dbt_build` created Silver and Gold and all tests passed.

### 8.2 Silver layer: clean and unify

Silver is the trusted cleaned layer. It trims strings, turns empty strings into NULL, standardizes city and state text, casts timestamps with `TRY_CONVERT(DATETIME2(6), ...)`, casts money to `DECIMAL(10,2)`, and casts IPCA to `DECIMAL(18,6)`.

| Silver table | Natural / merge key | Notes |
|---|---|---|
| `silver.orders` | `order_id` | One row per order. Keeps simulated `status` and original `final_status` |
| `silver.customers` | `customer_id` | `customer_id` is one per order record; `customer_unique_id` groups the real person |
| `silver.sellers` | `seller_id` | One row per seller |
| `silver.products` | `product_id` | Category English name folded in later in Gold |
| `silver.category_translations` | `category_name` | Small lookup table |
| `silver.order_items` | `order_id`, `order_item_id` | One row per item line |
| `silver.order_payments` | `order_id`, `payment_sequential` | One row per payment line; an order can have several payments |
| `silver.order_reviews` | `review_id`, `order_id` | Composite key because some review IDs repeat in the raw CSV |
| `silver.ipca` | `month` | One row per month |

### 8.3 Gold layer: model for analytics

Gold is modelled as a **star schema**, specifically a **fact constellation** because there are several fact tables sharing the same dimensions. Each fact keeps its own grain, so payments, items and reviews are never multiplied by joining them together.

| Gold table | Type | Grain | Key |
|---|---|---|---|
| `gold.dim_date` | Dimension | One row per calendar day | `date_key` (YYYYMMDD) |
| `gold.dim_customers` | Dimension | One row per `customer_id` | `customer_id` |
| `gold.dim_sellers` | Dimension | One row per seller | `seller_id` |
| `gold.dim_products` | Dimension | One row per product | `product_id` |
| `gold.dim_ipca` | Dimension | One row per month | `month` / `month_key` |
| `gold.fact_orders` | Fact | One row per order | `order_id` |
| `gold.fact_order_items` | Fact | One row per order item line | `order_id`, `order_item_id` |
| `gold.fact_order_payments` | Fact | One row per payment line | `order_id`, `payment_sequential` |
| `gold.fact_order_reviews` | Fact | One row per review | `review_id`, `order_id` |

Important keys and measures in `fact_orders`:

- `order_date_key` joins to `dim_date.date_key`.
- `customer_id` joins to `dim_customers.customer_id`.
- `status` is the simulated lifecycle status.
- `final_status` is the original Olist order outcome.
- `item_total` is the sum of item price plus freight for the order.
- `revenue_amount` is the sum of payment values for the order.
- `delivery_days` is delivered date minus approved date.

The modelling is **SCD Type 1 style** for dimensions: latest values overwrite previous values by natural key. Historical monthly snapshots still exist in Bronze if SCD Type 2 is needed later.

### 8.4 `customer_id` vs `customer_unique_id`

This is a common source of confusion.

- `customer_id` is one customer record per order. It is the join key between `fact_orders` and `dim_customers`.
- `customer_unique_id` groups the same real person across multiple orders. It repeats in `dim_customers`, so do not join on it directly. Use it for distinct real customer counts and top customer ranking.

### 8.5 `order_item_id` vs `product_id`

- `order_item_id` is the line number inside one order. It is part of the composite key with `order_id`.
- `product_id` identifies the product in the catalogue. It joins `fact_order_items` to `dim_products` and can appear in many orders.

---

## 9. Data model, schemas and ERD

### 9.1 Gold star schema ERD

```mermaid
erDiagram
    dim_customers ||--o{ fact_orders : "customer_id"
    dim_date ||--o{ fact_orders : "order_date_key"
    fact_orders ||--o{ fact_order_items : "order_id"
    dim_products ||--o{ fact_order_items : "product_id"
    dim_sellers ||--o{ fact_order_items : "seller_id"
    fact_orders ||--o{ fact_order_payments : "order_id"
    fact_orders ||--o{ fact_order_reviews : "order_id"

    dim_customers {
        string customer_id PK
        string customer_unique_id
        string zip_code_prefix
        string city
        string state
    }

    dim_sellers {
        string seller_id PK
        string zip_code_prefix
        string city
        string state
    }

    dim_products {
        string product_id PK
        string category_name
        string category_name_english
        int name_length
        int description_length
        int photos_qty
        int weight_g
        int length_cm
        int height_cm
        int width_cm
    }

    dim_date {
        int date_key PK
        date full_date
        int year
        int quarter
        int month
        string month_name
        int day
        int day_of_week
        string day_name
        int is_weekend
    }

    dim_ipca {
        int month_key
        string month PK
        decimal ipca_index
    }

    fact_orders {
        string order_id PK
        string customer_id FK
        int order_date_key FK
        string status
        string final_status
        datetime approved_at
        datetime shipped_at
        datetime delivered_at
        datetime estimated_delivery_at
        decimal item_total
        decimal revenue_amount
        int delivery_days
    }

    fact_order_items {
        string order_id PK
        int order_item_id PK
        string product_id FK
        string seller_id FK
        decimal price
        decimal freight_value
        decimal line_total
    }

    fact_order_payments {
        string order_id PK
        int payment_sequential PK
        string payment_type
        int payment_installments
        decimal payment_value
    }

    fact_order_reviews {
        string review_id PK
        string order_id PK
        int review_score
        string comment_title
        string comment_message
        datetime answered_at
    }
```

`dim_ipca` is a standalone monthly dimension. It is not joined by a foreign key because IPCA is joined by month or year-month at query time through the date dimension attributes.

The source PostgreSQL ERD is in [docs/local-db-schema.md](docs/local-db-schema.md).

### 9.2 Schemas in the Fabric workspace

| Location | Schema / folder | Objects |
|---|---|---|
| `olist_lakehouse` | `Files/bronze` | Raw Parquet files per `load_date=<cutoff>/<table>` and `ipca.json` |
| `olist_lakehouse` | `bronze` | Delta tables: `orders`, `order_items`, `order_payments`, `order_reviews`, `customers`, `sellers`, `products`, `category_translations`, `ipca` |
| `olist_lakehouse` | `control` | `bronze_batches` batch bookkeeping |
| `olist_warehouse` | `dbo` | `pipeline_control` main extraction watermark; stored procedure `usp_update_bronze_watermark` |
| `olist_warehouse` | `silver` | 9 cleaned incremental tables listed in section 8.2 |
| `olist_warehouse` | `gold` | 9 star schema tables listed in section 8.3 |
| `olist-source-db` PostgreSQL | `olist` | 8 operational source tables plus `load_runs` audit table |

Fabric Warehouse foreign keys, if declared, are metadata only (`NOT ENFORCED`). No `ON DELETE CASCADE` is supported. The pipeline is append and upsert based, so deletes from the source would need a separate soft-delete or CDC strategy.

---

## 10. Power BI report design

The report is stored as a Power BI Project in [`powerbi/`](powerbi/README.md):

```text
powerbi/
|-- OlistSales.pbip
|-- OlistSales.Report/           # enhanced PBIR report definition
`-- OlistSales.SemanticModel/    # TMDL DirectQuery semantic model
```

The semantic model connects in DirectQuery mode to the Fabric Warehouse `gold` schema. It uses 9 Gold tables and 15 DAX measures, including total revenue, total orders, average order value, average delivery days, unique customers, revenue per customer, customer orders, customer revenue, latest reporting month, total item value, payments, installments, reviews, average review score and latest IPCA index.

The report has one page, **Overview**, with:

- KPI cards: latest reporting month, total revenue, total orders, average order value, average delivery days, unique customers, revenue per customer.
- **Revenue Trend** line chart by order date with revenue in Brazilian real (`R$`).
- **Top 10 Customers by Revenue** table grouped by `customer_unique_id`, with state, orders and revenue.
- **Revenue by State** horizontal bar chart, sorted highest first.
- **IPCA Index** line chart by month.
- **Orders by Final Status** column chart with data labels.

Money measures use the Brazilian real format `R$ #,0.00`. Charts have labelled axes and readable titles. The top customers table uses a visual Top N filter on customer revenue.

The report was rebuilt from the earlier three-page design (Overview, Customers, Payments and Reviews) into one consolidated page. The old day-of-week revenue chart and payment and review visuals were removed. Revenue trend got a currency sign, axes got titles, revenue by state moved to the main page, and top customers by revenue was added.

Because the model is DirectQuery, each new monthly dbt load appears in the report without importing a new dataset. There is also no semantic model refresh activity anywhere in the pipeline: DirectQuery queries the Warehouse `gold` tables at report time, so the dashboard reflects new Gold rows as soon as dbt finishes — no scheduled refresh, no "Refresh semantic model" step, and no Power BI dataset reload is needed after a monthly load.

Known report follow-up:

- The Orders by Final Status visual should use `fact_orders.final_status` (real Olist outcome) instead of the simulated `status` column. This is a small field change in Power BI Desktop.

---

## 11. Month-by-month report evolution

The pipeline was replayed month by month and the same DirectQuery report was checked after each load. This shows the report updating as new months arrive.

Note that no semantic model refresh activity runs between loads. The dashboard updates on its own because DirectQuery queries the `gold` tables live — there is no refresh step to schedule or trigger after the pipeline finishes.

| Report month | Latest Reporting Month | Total Revenue | Total Orders | Avg Order Value | Avg Delivery Days | Unique Customers | Revenue per Customer |
|---|---|---:|---:|---:|---:|---:|---:|
| Sep 2017 | Sep 2017 | R$ 4.46M | 28K | R$ 161.56 | 11.4 | 27K | R$ 166.44 |
| Oct 2017 | Oct 2017 | R$ 5.24M | 32K | R$ 162.54 | 11.4 | 31K | R$ 167.58 |
| Nov 2017 | Nov 2017 | R$ 6.43M | 40K | R$ 161.75 | 11.4 | 39K | R$ 166.83 |
| Dec 2017 | Dec 2017 | R$ 7.31M | 45K | R$ 160.89 | 11.7 | 44K | R$ 165.99 |

### September 2017

![Power BI Overview Sep 2017](docs/images/powerbi-overview-2017-09.png)

### October 2017

![Power BI Overview Oct 2017](docs/images/powerbi-overview-2017-10.png)

### November 2017

![Power BI Overview Nov 2017](docs/images/powerbi-overview-2017-11.png)

### December 2017

![Power BI Overview Dec 2017](docs/images/powerbi-overview-2017-12.png)

What changed over time:

- Latest Reporting Month moves from Sep 2017 to Oct, Nov and Dec 2017 as new loads arrive.
- Total Revenue grows from R$ 4.46M to R$ 7.31M.
- Total Orders grows from 28K to 45K, tracking visible source orders.
- Unique Customers grows from 27K to 44K.
- Average Order Value stays stable around R$ 160 to R$ 162.
- Average Delivery Days stays around 11.4 and reaches 11.7 in December.
- Revenue Trend extends one month each time. November shows a large peak, then December comes lower.
- Top customers table updates as new customers and revenue enter Gold.
- IPCA Index line extends with each month.
- Orders by Final Status shows growing delivered volume as orders move through the simulated lifecycle.

---

## 12. Validation and test evidence

### 12.1 Verified checkpoint at September 2017

At source cutoff `2017-09-30`:

| Table | Rows |
|---|---:|
| `orders` | 27,582 |
| `order_items` | 30,939 |
| `order_payments` | 29,253 |
| `order_reviews` | 25,868 |
| `customers` | 27,582 |
| `sellers` | 1,384 |
| `products` | 11,562 |
| `category_translations` | 71 |
| `ipca` | loaded monthly |

Silver and Gold counts matched, and `dbt build` completed with all models and tests green.

### 12.2 dbt build tests

- `dbt build` runs 18 models and 33 data tests, 51 total build nodes.
- Silver tests: unique and not-null keys, relationship checks between orders, items, payments, reviews, products and sellers, plus IPCA month uniqueness.
- Gold tests: unique and not-null dimension and fact keys, plus relationships from facts to dimensions and from child facts to `fact_orders`.
- A successful development run after fixing Bronze visibility passed all 45 steps of that earlier version, as shown in the dbt screenshot above.

### 12.3 Idempotency

- Re-running the same source cutoff writes 0 rows.
- Re-running Silver incremental models does not duplicate rows because each merge key is unique and dedup keeps the latest `load_date`.
- Rerunning a Fabric pipeline after watermark update sees no new month and does not duplicate Bronze batches.
- `control.bronze_batches` records `table_name`, `load_date`, `row_count` and `status = success` for every Bronze batch.

---

## 13. Lessons learned and engineering decisions

- **A static dataset can still teach incremental loading.** Simulating monthly as-of snapshots on PostgreSQL gave a realistic source that overwrites rows, while Bronze preserved history.
- **Raw files and Delta tables are different zones.** Parquet files are the landing zone, while Delta tables are queryable, transactional and support MERGE. Both have a purpose.
- **Control tables should have one job each.** The Warehouse watermark moves extraction forward, `control.bronze_batches` makes the raw-to-Delta step idempotent, and `olist.load_runs` audits source loads. Keeping them separate made the pipeline easier to debug and reset.
- **Grain comes first.** Orders, items, payments and reviews are separate facts. Joining them together would multiply revenue. Keeping each fact at its own grain avoided fan-out.
- **Keys do the matching.** Surrogate and natural keys must be understood before joining. `customer_id` joins facts to the customer dimension, while `customer_unique_id` groups the real person. `order_item_id` is a line inside an order, while `product_id` is the catalogue product.
- **Idempotency must be tested.** Re-running a cutoff or an incremental load should write no duplicates and leave counts unchanged.
- **Orchestration success is not enough.** Data quality tests and run logs are the real proof that a pipeline loaded the right data. Monitoring should watch data outcomes, not only activity status.
- **Keep logic in the database, not in the pipeline.** The watermark `UPDATE` lives in `dbo.usp_update_bronze_watermark`, which the pipeline calls through a Stored procedure activity. That makes it a reusable Warehouse object with a typed `@load_date` parameter, versioned with the rest of the warehouse.
- **Warehouse constraints are metadata only in Fabric.** Referential integrity, deletes and upserts must be designed in the ETL layer because foreign keys are not enforced and cascade delete is unavailable.
- **Report design is part of data modelling.** The same Gold model became easier to use after the report was consolidated and measures were formatted for business users.
- **DirectQuery keeps the report live.** As monthly loads arrived, the report reflected new Gold data without a separate import step — and without any semantic model refresh activity in the pipeline, because DirectQuery reads the Warehouse tables directly whenever a visual queries them.

---

## 14. Improvements and roadmap

### Next improvements

- [ ] **CI/CD:** add GitHub Actions to run dbt tests on pull requests, use Fabric deployment pipelines for dev/test/prod, and version environments cleanly.
- [ ] **Automate source simulation:** currently the source load script is run by hand on the PC. Add a scheduled job or Azure Function with secure settings.
- [ ] **Late-arriving and corrected records in Silver:** current Silver models assume chronological, forward-only monthly loads and filter with `MAX(load_date)` from each target table. A late-arriving or corrected historical row with an old `load_date` can be skipped. For production, identify affected keys from new Bronze batches, then pick the latest history across all Bronze for those keys, and track processed batches in an audit table. For small volumes, a full-dedup MERGE each run is simpler and safer.
- [ ] **IPCA completeness and inflation adjustment:** keep every month loaded and add inflation-adjusted revenue measures with a documented base month.
- [ ] **Optimise Gold incremental loads:** Gold currently reads all Silver rows and merges. Add a `load_date` or modified timestamp watermark for larger data volumes.
- [ ] **Monitoring and alerts:** pipeline run history table, failure alerts to email or Teams, freshness checks and row-count anomaly checks. The hidden dbt failure showed why this matters.
- [ ] **More data quality tests:** freshness, accepted values, uniqueness beyond keys, and source-to-target reconciliation counts.
- [ ] **Handle deletes:** decide on soft delete or change data capture. Fabric foreign keys are not enforced and cascade delete is not available.
- [ ] **Report fixes and polish:** switch Orders by Final Status to `final_status`, add bookmarks, mobile layout, tooltips and more report screenshots.
- [ ] **Security hardening:** private endpoints for storage, least-privilege access, managed identity where possible, Key Vault for secrets.
- [ ] **Cost and capacity:** review Fabric trial capacity limits (F4 has limited concurrent Spark jobs), choose appropriate SKU for production.

---

## 15. Data sources and attribution

- **Olist Brazilian E-Commerce dataset**, Olist and Kaggle: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
- **IPCA inflation index**, Instituto Brasileiro de Geografia e Estatistica (IBGE), SIDRA table 1737, variable 2266: https://sidra.ibge.gov.br/tabela/1737
