# Progress notes - where we are (updated 2026-12-20)

Read this first when continuing the work in a new chat. Then read [README.md](../README.md) and
[working-preferences.md](working-preferences.md) (working rules: simple English, no em dashes,
no repo bloat, ask before adding files).

## How to continue in a new chat (short version)

- We finished the **operations engine** phase on 2026-12-19. The next phase is **Fabric**.
- GitHub branch `dev` is up to date. The repo has no local changes.
- Azure: resource group `rg-olist-ecommerce-ops`, South Africa North. Storage `olistdata`, Postgres `olist-source-db`. **No Azure Function**: the Function App was deleted on 2026-12-20, the operations engine is run from the PC with the Python script.
- Azure PostgreSQL is the "external source" that the Fabric pipeline reads from. Its `public` schema was wiped on 2026-12-20 to start again: run the baseline first.
- Local `.env` in the **project root** (gitignored) has the 6 settings: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING`. Moved from `data/.env` on 2026-12-20 (the script now reads `PROJECT_ROOT/.env`).
- The user has a **Fabric trial** (registered with an Azure-created user).
- Fabric: workspace `olist-ecommerce-fabric` and lakehouse `olist_lakehouse` are created. A PostgreSQL connection to `olist-source-db` was made (SSL must be Require).
- **Source schema is now `olist`** (not `public`), changed 2026-12-21. The script runs `SET search_path TO olist, public` on every connection.
- Source was replayed after the schema change, one month at a time: baseline `2017-06-30` (14,940 orders), `2017-07-31` (18,966 visible: 4,026 inserted, 1,053 updated). Source max = `2017-07-31`.
- **Bronze pipeline `pl_olist_ingest` is complete and automatic:** two lookups (watermark from `pipeline_control`, source date from PostgreSQL `olist.load_runs`), ForEach copy of 7 tables + full `category_translations`, then the `UpdateControl` notebook advances the watermark. **No dates are typed in Fabric.**
- Bronze files: `olist_lakehouse/Files/bronze/load_date=<date>/<table>/`, Parquet, Overwrite. Folders: `load_date=2017-06-30` (baseline, 14,940 orders) and `load_date=2017-07-31` (July change rows only, 5,079 order rows: 4,026 new + 1,053 updated).
- **Silver is built and verified** (`nb_silver`, Delta tables in lakehouse Tables): `silver_orders`, `silver_order_items`, `silver_order_payments`, `silver_order_reviews`, `silver_customers`, `silver_sellers`, `silver_products`, `silver_category_translations`, plus `silver_watermark`. After July: orders 18,966 (14,940 + 4,026; the 1,053 updated were updated in place), order_items 21,198, order_payments 20,187, order_reviews 17,166, customers 18,966, sellers 1,128, products 8,461, category_translations 71. All match the source. Silver watermark = `2017-07-31`.
- **Next: Gold** (star schema, Delta MERGE by key), external sources (IPCA, holidays), Power BI. Optional: add `nb_silver` as a pipeline activity after `UpdateControl`; If Condition; schedule trigger.

## Scope

In scope: Olist E-Commerce (the 9 CSV files), IBGE IPCA (monthly inflation), Nager.Date (public holidays). Nothing else.
On 2026-12-19 the main README and the validation doc were cleaned to match this scope.

## What is done

The operations engine is a Python script run from the PC. It is the simulated external operational database (Azure PostgreSQL) for the Fabric layer.

Code lives in `olist_operations/`:

- `run_batch_load.py` - the monthly as-of batch load. Run by hand, one cutoff per run: first with `--cutoff 2017-06-30`, then without a cutoff for the next month.
- `upload_csvs.py` - copies `olist__data/` to the local folder `data/blob/olist-raw/` (offline runs only).
- `README.md`.
- No longer used (Function App deleted): `function_app.py`, `host.json`, `requirements.txt` are still in the repo but are dead. Delete them when convenient.

Where the data comes from and goes to:

- Reads CSVs from Azure Blob container `olist-raw` when `AZURE_STORAGE_CONNECTION_STRING` is set, otherwise from the local `data/blob/olist-raw/` folder.
- Writes to Azure PostgreSQL when the `PG*` settings exist, otherwise to the local SQLite file `data/local_operational.db`.
- Settings come from the `.env` file in the project root first, then from environment variables. (Environment first caused a real bug: a stale 6-character `PGPASSWORD` in the VS Code terminal beat the correct 8-character one in `.env` and gave `28P01 password authentication failed`.)

Schema and ERD: [local-db-schema.md](local-db-schema.md)

## Loads done (Azure PostgreSQL, database `olist-source-db`)

> **Wiped on 2026-12-20.** The `public` schema was dropped and recreated, so these rows are history only. A fresh baseline has to be loaded again (see "Fabric phase").

| # | Cutoff | Type | Orders inserted | Orders updated | Run from |
|---|---|---|---:|---:|---|
| 1 | 2017-06-30 | first_load (baseline) | 14,940 | 0 | PC |
| 2 | 2017-07-31 | monthly | 4,026 | 1,053 | PC |
| 3 | 2017-08-31 | monthly | 4,331 | 1,466 | PC |
| 4 | 2017-09-30 | monthly | 4,285 | 1,390 | PC |
| 5 | 2017-09-30 | re-run (idempotency test) | 0 | 0 | PC |
| 6 | 2017-09-30 | re-run (blob-read test) | 0 | 0 | PC |
| 7 | 2017-10-31 | monthly | 4,631 | 1,575 | Azure Function |
| 8 | 2017-11-30 | monthly | 7,544 | 1,560 | Azure Function |

- Runs 1-5 were first done on local SQLite. Azure PostgreSQL matched SQLite exactly for the 4 cutoffs through 2017-09-30 (row by row, all 8 tables), then got the same 4 cutoffs again from the PC.
- October and November counts match the monthly order totals in `docs/source-matching-validation.md` (4,631 and 7,544).
- Azure PostgreSQL totals after run 8: orders 39,757 · order_items 44,926 · order_payments 41,976 · order_reviews 35,078 · customers 39,757 · sellers 1,721 · products 15,819 · category_translations 71 · load_runs 8.
- Latest order timestamp in Azure: created_at 2017-11-30 23:36:03, updated_at 2017-11-30 23:59:09.
- The "current date" of the operational DB = `select max(cutoff_date) from load_runs where run_status = 'success'` -> 2017-11-30. The next run loads 2017-12-31.
- Local SQLite `data/local_operational.db` is still at 2017-09-30 (offline test copy only).

## Azure resources (resource group `rg-olist-ecommerce-ops`, region South Africa North)

- **Storage account `olistdata`**: Standard LRS, Hierarchical namespace on (ADLS Gen2), Hot, anonymous access disabled, TLS 1.2, secure transfer on.
  - Container `olist-raw` (private): the 9 Olist CSVs.
  - Leftovers from the deleted Function App, safe to delete: container `deployment-packages`, containers `azure-webjobs-hosts`, `azure-webjobs-secrets`, the App Insights resource and the Flex Consumption plan `ASP-rgolistecommerceops-ae9c`.
  - Networking: public access enabled, scope "Enable from all networks".
- **PostgreSQL Flexible Server `olist-source-db`**: Burstable B1ms (1 vCore, 2 GiB), 32 GiB storage, P6 (240 IOPS), PostgreSQL 18, database `olist-source-db`, admin `olistadmin`, backup 7 days, no HA, geo-redundant backup off.
  - Networking: public access, firewall rule for the home IP + "Allow public access from any Azure service within Azure to this server".
  - Home IP can change. If PC connections time out, add the new IP in Networking -> Firewall rules. Old rules can be deleted.
- **Function App `olist-operations-engine`**: **deleted 2026-12-20.** The source replay is now driven from the PC by `run_batch_load.py`.
- **Credentials**: only in the local `.env` in the project root (gitignored). Never in the repo. The Postgres password and the storage key were visible in chat/editor, so rotate them (Postgres -> Reset password; Storage -> Access keys -> Rotate) and update `.env`.
- **Cost**: about $9-10 for 2 weeks (B1ms compute ~$7.2 + storage ~$2.3 + blob cents). Delete the resource group when done.

## Lessons learned (good interview story)

1. `run_batch_load.py` does not guess the first load. With an empty `load_runs` and no `--cutoff`, it stops with "No previous load found. Pass the first cutoff, e.g. --cutoff 2017-06-30". So after a wipe the baseline must be loaded explicitly; only later months continue automatically from the last successful cutoff.
2. Proper hardening (not done): private endpoint for blob and for Postgres, selected networks only. A private endpoint costs about $7/month each.
3. When querying from VS Code PostgreSQL extension: SSL Mode must be Require and the database must be `olist-source-db` (not `postgres`). Without SSL Azure returns a `no pg_hba.conf entry ... no encryption` error.
4. History: an Azure Function App (timer, HTTP) was built earlier and removed on 2026-12-20. It only continued from an existing `load_runs` row, so after the wipe it failed with the "No previous load found" error. The project now runs the source replay from the PC script.

## Local environment (the PC)

- Windows, Python 3.14 (`python`). Installed Python packages: `pg8000` 1.31.8, `azure-storage-blob` 12.31.1. `psycopg` was tried and removed (its DLL was blocked by Windows Application Control).
- VS Code opens the repo root. `olist_operations/.venv` exists; it is gitignored and can be deleted.
- `.env` exists in the project root (gitignored) and has the 6 settings. Because it exists, any run of `run_batch_load.py` goes to Azure (Blob + PostgreSQL). To run against SQLite + local CSV folder, rename the file (or unset the variables).
- `data/local_operational.db` (SQLite) is at 2017-09-30 and is only the offline dev copy.
- `olist__data/` holds the 9 raw CSV files (local only, not in git).
- Azure Data: VS Code PostgreSQL extension works when SSL Mode = Require and database = `olist-source-db`.

## Git

- Branch `dev`. 2026-12-20: `.env` moved to the project root, `run_batch_load.py` reads it from there, and the docs were rewritten to drop the Azure Functions design. Check `git status` / `git log -3` for the latest state.
- Earlier commits on `dev`:
  - `98408b3` Add local operations engine MVP: CSV upload and monthly batch loads
  - `e3d771c` Add Azure operations engine: Blob -> Azure Function -> PostgreSQL (Function since removed)
  - `fbb87c8` Rewrite README in plain English and align docs with scope
  - `e8b1d92` README: explain clearly that the source simulation is monthly, not real time
- PR link to merge `dev` into `main`: https://github.com/LamelK/olist-ecommerce-fabric-pipeline/compare/main...dev (not opened yet).
- `data/`, `olist__data/`, `.venv` and `.env` (now in the project root) are gitignored and stay local.

## Fabric phase - in progress

Where we are in Fabric (updated 2026-12-21): Bronze and Silver built and verified; Gold is next.

**Built in the workspace `olist-ecommerce-fabric`:**

- Lakehouse `olist_lakehouse`. PostgreSQL connection to `olist-source-db` (SSL = Require).
- `load_config` Delta table (8 rows: `table_name`, `load_type`, `filter_column`), created by notebook `setup_load_config`. Built for the metadata-driven route but **not wired in** (the simple route won; keep it for later).
- `pipeline_control` Delta table: **two columns only**: `pipeline_name` = `olist_ingest`, and the watermark renamed `last_successful_fabric_load_date` (what Fabric read so far; seed `1900-01-01` = nothing yet). The old `source_load_date` column was dropped.
- **Final design: two lookups, no dates typed in Fabric.** The source date comes from PostgreSQL `olist.load_runs`; the control table only keeps the watermark. `source_load_date` is NOT maintained by hand.
- `pipeline_control` reset notebook: a Markdown cell explains in 4 lines that `1900-01-01` = "nothing read yet", the pipeline moves the date forward, and it is only run for a fresh start.
- **Debugging tip:** when the pipeline seemed to ignore the date, the value printed by the notebook was the clue. Run the notebook from the pipeline and read its output in the monitor.
  - `LookupControl` (Lookup, lakehouse `olist_lakehouse`, table `pipeline_control`, **First row only** ticked) gives `@activity('LookupControl').output.firstRow.last_successful_fabric_load_date`.
  - `LookupSourceCutoff` (Lookup, **PostgreSQL** connection, Query mode):
    `SELECT MAX(cutoff_date) AS source_load_date FROM load_runs WHERE run_status = 'success'`
    gives `@activity('LookupSourceCutoff').output.firstRow.source_load_date` (e.g. `2017-07-31`).
  - Arrows (On success): `LookupControl` -> `LookupSourceCutoff` -> `ForEachTable` and `LookupSourceCutoff` -> `CopyCategoryTranslations`. An activity can only read the output of an ancestor.
  - `CopyTable` (inside `ForEachTable`, which loops over `@pipeline().parameters.table_names`, sequential), source in **Query** mode:
    `SELECT * FROM @{item()} WHERE updated_at >= '@{activity('LookupControl').output.firstRow.last_successful_fabric_load_date}' AND updated_at < '@{formatDateTime(addDays(activity('LookupSourceCutoff').output.firstRow.source_load_date, 1), 'yyyy-MM-dd')}'`
    Half-open window: `>=` the watermark and `<` the day after the source cutoff, so the whole last day of the month is included (`updated_at` is a timestamp like `2017-07-31 23:36:03`; comparing `<= '2017-07-31'` would mean midnight and skip that day).
    Destination: Root folder **Files**, folder path `bronze/load_date=@{activity('LookupSourceCutoff').output.firstRow.source_load_date}/@{item()}`, file `@{item()}.parquet`, **Format = Parquet** (must be set, the default wrote JSON text with a `.parquet` name), File write behavior **Overwrite**.
  - `CopyCategoryTranslations` (outside the loop): `SELECT * FROM olist.category_translations`, folder path `bronze/load_date=@{activity('LookupSourceCutoff').output.firstRow.source_load_date}/category_translations`, full copy, Format Parquet, Overwrite.
  - `LookupConfig` is still on the canvas but unused.
  - **`UpdateControl`** (Notebook activity, after both copies, On success arrows from `ForEachTable` and from `CopyCategoryTranslations`): runs notebook `nb_update_watermark` (attached to `olist_lakehouse`). Activity parameter: **Name** `new_watermark`, **Type** String, **Value** `@activity('LookupSourceCutoff').output.firstRow.source_load_date`. Do not fill in the Spark settings (the trial picks its own).
    Notebook code:
    - Cell 1, **marked as a parameter cell** (cell menu -> Toggle parameter cell, shows a "Parameters" tag): `new_watermark = "2017-07-31"` (default for running the notebook by hand only).
    - Cell 2:
      `spark.sql(f"UPDATE pipeline_control SET last_successful_fabric_load_date = '{new_watermark}' WHERE pipeline_name = 'olist_ingest'")`
      `display(spark.table("pipeline_control"))`
    - **Verified working at 20:19 on 2026-12-20:** run from the pipeline, the watermark moves to the value of `LookupSourceCutoff` by itself. The hardcoded default in the notebook is overridden by the pipeline parameter.
    - **Why it "did not work" at first:** the cell was not marked as a parameter cell, so Fabric ignored the pipeline value and the notebook kept the hardcoded `"2017-07-31"`. There was no error, the UPDATE succeeded with the wrong (old) date. Lesson: a notebook parameter only arrives in a **parameter cell** with the same name.
    - The `notebookutils` helpers we tried (`notebookutils.notebook.getArgument`, `mssparkutils.widgets`, `dbutils.widgets`) do **not** exist in this Fabric session. The parameter cell is the way.
    - A Script activity cannot be used for this: it cannot connect to a lakehouse (`I cannot choose lakehouse in a script`). Notebook is the way to write to `pipeline_control`.
  - Other errors hit while wiring (all fixed):
    - 17:55 `property 'source_load_date' doesn't exist, available properties are 'pipeline_name, last_successful_fabric_load_date'`: a copy still read `source_load_date` from `LookupControl`. Rule: the watermark `last_successful_fabric_load_date` comes from `LookupControl`; `source_load_date` comes from `LookupSourceCutoff`.
    - `cannot reference action 'LookupSourceCutoff'. Action ... must either be in 'runAfter' path, or be a Trigger`: `UpdateControl` read the lookup without being its descendant. Fix: arrows `ForEachTable` -> `UpdateControl` and `CopyCategoryTranslations` -> `UpdateControl`.
    - Notebook activity HTTP 430 `TooManyRequestsForCapacity`: trial Spark pool busy / a session stuck. Cancel in Monitoring hub, wait a minute, run again. Make sure `UpdateControl` is outside the loop.
    - `[PARSE_SYNTAX_ERROR] Syntax error at or near 'LookupSourceCutoff'`: the `@{activity(...)}` text was run in a SQL editor instead of being placed in a pipeline activity field. Pipeline expressions only resolve inside the pipeline.
    - An attempt to use pipeline **variables** (`previous_load_date`, `current_load_date`, Set variable activities) was abandoned: errors "Parameter ... was not found", "output of variable ... not a variable of the current pipeline". Deleted. Variables must be declared in the pipeline Variables tab; we read the lookup outputs directly.
- SQL analytics endpoint of the lakehouse works (T-SQL). It only sees registered **Delta tables** (`load_config`, `pipeline_control`), not the Bronze Parquet folders in `Files`.
- Source DB after the 19:40 wipe attempt: PostgreSQL said `no schema has been selected to create in` because the script only runs `CREATE TABLE IF NOT EXISTS`, never `CREATE SCHEMA`. Fix run in the query window on `olist-source-db`: `CREATE SCHEMA IF NOT EXISTS <schema> AUTHORIZATION olistadmin; ALTER SCHEMA <schema> OWNER TO olistadmin; ALTER DATABASE "olist-source-db" SET search_path TO <schema>, public;` then rerun the script.
- **Schema change (2026-12-21):** the source tables now live in the **`olist` schema**, not `public`. `run_batch_load.py` runs `SET search_path TO olist, public` on every connection right after connecting (the `ALTER DATABASE ... SET search_path` does not apply to an already open connection; the VS Code window kept showing `public`). `ALTER DATABASE` is still set for other clients. Fabric: `LookupSourceCutoff` query must be `SELECT MAX(cutoff_date) AS source_load_date FROM olist.load_runs WHERE run_status = 'success'`, and `CopyCategoryTranslations` must read `olist.category_translations` (the `CopyTable` loop copies bare table names, so the Fabric PostgreSQL connection also needs `olist` first in its search path, or the loop query needs `olist.@{item()}`). After the switch the source was replayed from scratch in `olist`: `2017-06-30` then `2017-07-31` (the earlier 3-month load was from before the switch and is gone).
- Decisions: keep the naming `load_date` in Fabric (the source column stays `cutoff_date`; they are the same date). Keep the business `updated_at` as the change column; a technical `record_modified_at` would be the production improvement but is not needed in this simulation.

**Silver layer (built 2026-12-21, verified):**

- Notebook `nb_silver`, attached to `olist_lakehouse`; two code cells: Cell 1 = config `TABLES` (merge key + date columns per table), Cell 2 = the run.
- Chosen design: **incremental Silver (Option A)**, not full rebuild. Reason: closer to a real project at scale; a retry is safe because Delta MERGE by full primary key is idempotent (a re-merge updates the same rows, no duplicates).
- Merge keys: `orders` order_id; `order_items` (order_id, order_item_id); `order_payments` (order_id, payment_sequential); `order_reviews` (review_id, order_id); `customers` customer_id; `sellers` seller_id; `products` product_id; `category_translations` category_name. One row per key = SCD Type 1 for Silver; all versions stay in Bronze.
- Cleaning in Silver: timestamps cast to `timestamp` (source columns are TEXT in PostgreSQL); strings trimmed, empty -> NULL; `state` upper, `city` initcap; `price`, `freight_value`, `payment_value` to `decimal(10,2)`. No rows dropped, no business values changed. Products with no category stay NULL.
- Technical columns added in Silver only: `load_date` (date, from the folder), `ingestion_timestamp` (now). `pipeline_run_id` / `source_table` were discussed, not added.
- Watermark: Delta table `silver_watermark` (one column `watermark_date`). Cell 2 reads it -> lists `Files/bronze/load_date=*` folders newer than it -> processes them in date order -> merges -> writes the newest date to `silver_watermark` at the end. No table yet = first run, processes all folders. `silver_orders` and `silver_watermark` were first created by hand for `2017-06-30`, then the loop code replaced the manual cells.
- Verified: run 1 (watermark 1900-01-01, folder 2017-06-30) created all 8 tables, counts equal to the source baseline. Run 2 (after July source load + pipeline, folder 2017-07-31) printed `silver_orders: 18966 rows` = 14,940 + 4,026; the 1,053 updated orders were updated in place (not 20,019). All tables matched the source.
- Not yet done for Silver: data-quality assertions (validation doc section 4) not written into the notebook yet; `nb_silver` not yet added as a pipeline activity (run by hand after the pipeline).
- Bronze facts learned for the record: source CSV numbers arrive as float/real and some ids as text; the engine writes timestamps as text (`created_at TEXT`); Bronze therefore has string dates and Silver casts them. Bronze holds one version per record per month (month-end state); intra-month changes are not rows, but `approved_at`/`shipped_at`/`delivered_at` carry the dates. Olist CSVs: only `orders` and `order_reviews` change in the engine; every other table is insert-only. Duplicate `review_id` in the CSV (814) is why the review key is (review_id, order_id).

**Fabric rules we settled on:**

- Parameters: `@pipeline().parameters.X` (X must be in the Parameters tab). Variables: `@variables('X')` (X must be in the Variables tab). Never mix. In text fields (query, folder path) wrap as `@{ ... }`.
- An activity can only read another activity's output if it is a **descendant** (arrow, On success).
- Changing the destination to **Append** on re run duplicates; keep **Overwrite** for a folder.

**Next time (in order):**

- Source: done through `2017-07-31`. Each next month: `python olist_operations\run_batch_load.py` (no cutoff), Run `pl_olist_ingest`, then Run `nb_silver` (or add it as a pipeline activity).
- **Next: Gold layer.** Star schema from Silver with Delta MERGE by key. Grain rules: keep `order_items`, `order_payments`, `order_reviews` as separate fact-style tables (never join all to orders at once). Then external sources (IBGE IPCA, Nager.Date holidays) and Power BI.
- Not done yet: DQ assertions in Silver / `nb_silver` wired into the pipeline; If Condition; schedule trigger.
- Optional later: metadata route (`load_config` + Lookup + If Condition), native Delta partitioning (dropped: data is small), schedule trigger.
- Fabric capacity: a trial has a very small Spark pool. Notebook HTTP 430 `TooManyRequestsForCapacity` = cancel a stuck job in Monitoring hub, wait a minute, run again. Copy activities do not use Spark.
- Fabric items live in Fabric, not in git. Repo changes are code/docs only.

Fabric lessons from this session:

- **Copy job vs pipeline.** A Copy job can pick many tables, with Read method (Full or Incremental), Write method (Append, Overwrite, Merge, SCD2) and key columns. But it has no cutoff parameter and no per-month folder, so it cannot make our Bronze partitions. Use a **Data pipeline** with a Copy activity instead.
- **One Copy activity copies one table.** For 8 tables, 8 activities is fine, but the **standard** is one Copy activity inside a **ForEach** loop over a table list (or a metadata table for hundreds of tables). The loop's current row is `item()` (for a list of names) or `item().table_name` (for a list of rows from a lookup).
- **Partitioning in a pipeline** is done with a dynamic folder path in the Destination tab. Source must be in **Query** mode to use the `updated_at` filter. Folder path: `bronze/cutoff=@{pipeline().parameters.current_cutoff}/@{item()}` (cutoff first, then table, so each month is one folder with all tables).
- **Fabric has a PostgreSQL connector**, but not as "Azure SQL Database" (that is SQL Server, a different engine). Look for Azure Database for PostgreSQL / PostgreSQL. The source picker in a Copy activity allows only **one table** (or one query). The Copy job wizard is the one that lets you pick many tables.
- **Cutoffs are parameters, not hardcoded.** Default values only let you press Run. A schedule or later control table passes new dates. Nothing inside the SQL text is hardcoded.
- **Bronze = Parquet files in `Files`, not Delta tables.** The SQL analytics endpoint only reads registered (Delta) tables and views, not raw Parquet in `Files` (unlike Athena over S3). To query Bronze with SQL we must register it as Delta tables; Spark notebooks can read the Parquet directly.
- **The pipeline alone cannot do everything.** Watermark and run log (control table), Silver clean/dedupe, and Gold Delta MERGE need notebooks (PySpark) or SQL, called by the pipeline. That is normal Fabric practice.
- **Not every table has `updated_at`.** `category_translations` is a lookup (2 columns, about 71 rows) and never changes: load it as a full copy. `load_runs` is the ops audit table, not business data: leave it out of Bronze. `information_schema`, `pg_catalog` and `pg_toast` are PostgreSQL system schemas: never copy them. We chose **not** to change the source schema for this.
- **Key columns if Merge is ever used** (e.g. in a Gold notebook): `orders.order_id`, `customers.customer_id`, `sellers.seller_id`, `products.product_id`, `category_translations.category_name`; two columns for `order_items` (`order_id` + `order_item_id`), `order_payments` (`order_id` + `payment_sequential`), `order_reviews` (`review_id` + `order_id`).

Original plan agreed so far:

1. Fabric workspace + lakehouse. Done. Region: nearest to the Azure resources (South Africa North if offered, else the nearest).
2. Bronze: connect to Azure PostgreSQL `olist-source-db` as the external source.
   - Tables in source: customers, sellers, products, category_translations, orders, order_items, order_payments, order_reviews, load_runs (schema: docs/local-db-schema.md).
   - Incremental rule: `updated_at > previous_cutoff AND updated_at <= current_cutoff`.
   - Bronze keeps history: every extract is a new snapshot/partition, so all historical changes are kept there even though the operational DB overwrites rows.
   - Watermark = previous successful cutoff (control table fields are listed in the README "Incremental ingestion" section).
   - Note: the Fabric connector will need to reach Azure PostgreSQL. The Postgres firewall already has "Allow public access from any Azure service within Azure to this server" ticked. If Fabric still cannot connect, check firewall / networking first.
3. Silver: clean, validate, data quality assertions (list is in docs/source-matching-validation.md section 4). Gold: star schema with Delta MERGE by `order_id`. Grain rules: order_items / order_payments / order_reviews are many-per-order, keep facts separate.
4. External sources straight to Bronze (independent of the replay):
   - IBGE IPCA: `https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/201609-201810/variaveis/2266?localidades=N1[all]` (table 1737, variable 2266, monthly index).
   - Nager.Date holidays: `https://date.nager.at/api/v3/PublicHolidays/{2016|2017|2018}/BR`. Filter to national public holidays: `global == true AND 'Public' in types`.
   - Trend analysis range: 2017-01 to 2018-08 only (boundary months are tiny, see validation doc).
5. Fabric Data Factory: orchestration per cutoff, watermark control table, run logging.
6. Power BI report, architecture diagram, screenshots and walkthrough.
7. Optional later: budget alert on the subscription; delete `rg-olist-ecommerce-ops` when the demo is over; rotate the Postgres password and storage key.

Expected effort: the data is small (about 40k orders), so Fabric jobs will be fast. The time will go into learning the Fabric UI and the Silver/Gold modelling. Similar effort to the ops engine (a few sessions, not one afternoon).

## If something looks off next time

- Local run says timeout / cannot connect to Postgres: the home IP probably changed. Add the current IP in Postgres -> Networking -> Firewall rules.
- Script prints `No previous load found. Pass the first cutoff, e.g. --cutoff 2017-06-30`: the database is empty (after a wipe). Run it once with `--cutoff 2017-06-30`.
- Script goes to SQLite instead of Azure: the `.env` file is missing from the project root (it must be at the repo root, next to `README.md`).
- Fabric source asks for a table only: switch the source to **Query** mode to use the `updated_at` filter.
- `IsNotAParquetFile` when reading Bronze: the Copy activity Format was not Parquet (it wrote JSON text). Set Format = Parquet in both copies and re run.
- Save fails with "variable ... is not a variable of the current pipeline": variable used in an expression is not declared in the pipeline **Variables** tab. For the Lookup approach there are no variables at all.
- "The output of activity X can't be referenced since it is either not an ancestor": draw an On success arrow from `LookupControl` to the loop / copy.
- `property 'source_load_date' doesn't exist, available properties are 'pipeline_name, last_successful_fabric_load_date'`: a copy still reads `source_load_date` from `LookupControl`. It is in `LookupSourceCutoff`.
- Run fails with wrong/missing rows at the end of a month: the window must be `>= watermark AND < source_cutoff + 1 day`.
- Fabric cannot reach PostgreSQL: check Postgres -> Networking -> Firewall rules (Azure services allowance and the client IP).
- Notebook says `TooManyRequestsForCapacity` (HTTP 430): trial Spark pool busy. Cancel a stuck job in Monitoring hub, wait a minute, Run again.
- `column "updated_at" does not exist` on the copy: `category_translations` is in the loop list. It has no `updated_at`; it is copied by `CopyCategoryTranslations`.
- Spark `Py4JJavaError ... awaitResult` when reading Parquet: the message is cut off, look at the lines after `awaitResult` (usually path not found) or list the folder with `notebookutils.fs.ls("Files/bronze/cutoff=2017-11-30/orders")`.

## Useful commands (PowerShell, from project root)

```powershell
python olist_operations\run_batch_load.py --cutoff 2017-06-30   # baseline (fresh database only)
python olist_operations\run_batch_load.py                       # next month after last success
python olist_operations\upload_csvs.py                          # copy CSVs to local blob folder (offline)
```

`run_batch_load.py` picks the target from the settings: `PG*` set -> Azure PostgreSQL, missing -> local SQLite; `AZURE_STORAGE_CONNECTION_STRING` set -> Azure Blob, missing -> local folder. Settings are read from the `.env` file in the project root. To run fully offline, rename `.env`.