# Progress notes - where we are (updated 2026-12-19)

Read this first when continuing the work in a new chat. Then read [README.md](../README.md) and
[working-preferences.md](working-preferences.md) (working rules: simple English, no em dashes,
no repo bloat, ask before adding files).

## How to continue in a new chat (short version)

- We finished the **operations engine** phase on 2026-12-19. The next phase is **Fabric**.
- GitHub branch `dev` is up to date. The repo has no local changes.
- Azure: resource group `rg-olist-ecommerce-ops`, South Africa North. Storage `olistdata`, Postgres `olist-source-db`, Function App `olist-operations-engine`. All running and loaded through 2017-11-30.
- Azure PostgreSQL is the "external source" that the Fabric pipeline will read from.
- Local `data/.env` exists (gitignored) with the 6 settings: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING`.
- The user has a **Fabric trial** (registered with an Azure-created user).
- Fabric: workspace `olist-ecommerce-fabric` and lakehouse `olist_lakehouse` are created. A PostgreSQL connection to `olist-source-db` was made (SSL must be Require).
- Fabric pipeline `pl_olist_ingest` ran **green** on 2026-12-19 and loaded Bronze files for cutoff 2017-11-30: 8 table folders of Parquet under `olist_lakehouse/Files/bronze/cutoff=2017-11-30/<table>/`.
- Next: (1) confirm the second run did not duplicate files (one file per table folder, about 9,100 rows for `orders`), (2) register Bronze as Delta tables so the SQL endpoint can read it, (3) Silver, then Gold.

## Scope

In scope: Olist E-Commerce (the 9 CSV files), IBGE IPCA (monthly inflation), Nager.Date (public holidays). Nothing else.
On 2026-12-19 the main README and the validation doc were cleaned to match this scope.

## What is done

The operations engine is built and running on Azure. It is the simulated external operational database for the Fabric layer.

Code lives in `olist_operations/`:

- `run_batch_load.py` - the monthly as-of batch load (same script for Azure and local runs).
- `function_app.py` - Azure Function timer `monthly_ops_load`, schedule `0 0 0 1 * *` (00:00 UTC on the 1st of every month). It calls `run_batch_load(None)`.
- `host.json`, `requirements.txt` (`azure-functions`, `azure-storage-blob`, `pg8000`), `README.md`.
- `upload_csvs.py` - copies `olist__data/` to the local folder `data/blob/olist-raw/` (offline runs only).

Where the data comes from and goes to:

- Reads CSVs from Azure Blob container `olist-raw` when `AZURE_STORAGE_CONNECTION_STRING` is set, otherwise from the local `data/blob/olist-raw/` folder.
- Writes to Azure PostgreSQL when the `PG*` settings exist, otherwise to the local SQLite file `data/local_operational.db`.
- Settings come from environment variables first (Function App application settings), then `data/.env` (local runs).

Schema and ERD: [local-db-schema.md](local-db-schema.md)

## Loads done (Azure PostgreSQL, database `olist-source-db`)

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
  - Container `deployment-packages` (private): Flex Consumption deployment package (the zip Azure runs). Set in Function App -> Deployment settings -> Application package location. Before this the container was also named `olistdata`; it was deleted after the app was pointed to `deployment-packages` and redeployed.
  - Containers `azure-webjobs-hosts`, `azure-webjobs-secrets`: created and used by the Functions host (timer bookkeeping, keys).
  - Networking: public access enabled, scope "Enable from all networks".
- **PostgreSQL Flexible Server `olist-source-db`**: Burstable B1ms (1 vCore, 2 GiB), 32 GiB storage, P6 (240 IOPS), PostgreSQL 18, database `olist-source-db`, admin `olistadmin`, backup 7 days, no HA, geo-redundant backup off.
  - Networking: public access, firewall rule for home IP `102.32.50.78` + "Allow public access from any Azure service within Azure to this server" (needed by the Function).
  - Home IP can change. If PC connections time out, add the new IP in Networking -> Firewall rules. Old rules (e.g. `105.247.59.118`) can be deleted.
- **Function App `olist-operations-engine`**: Flex Consumption, Linux, Python, Application Insights on, plan `ASP-rgolistecommerceops-ae9c`.
  - Application settings: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING` (same values as local `data/.env`).
  - Function: `monthly_ops_load` (timer).
  - Instance memory: 512 MB (worked, a run takes 17-20 s). If a run ever fails from memory, set 2,048 MB.
  - Functions admin isolation: currently Off, so Code + Test -> Test/Run works. When On, the portal test returns 403 Forbidden (the portal calls the `/admin` endpoint and non-HTTP functions have no other URL). The timer works either way. Turn it back On after the demo if you want.
- **Credentials**: only in local `data/.env` (gitignored) and in the Function App application settings. Never in the repo. The Postgres password was typed in chat once; consider changing it (Postgres -> Reset password) and updating `data/.env` and the app setting.
- **Cost**: about $9-10 for 2 weeks (B1ms compute ~$7.2 + storage ~$2.3 + blob cents). Function runs are inside the free grant. Delete the resource group when done.

## Lessons learned (good interview story)

1. Flex Consumption stores the code zip in the storage account and reads it with the app's own identity. With storage set to "selected networks + my IP", the Function could not read its own package: the portal Functions list timed out and VS Code deploy failed with "Failed to get status of deployment". The "Allow Azure services on the trusted services list" checkbox did not help (it does not cover the Function managed identity). Fix: storage scope "Enable from all networks". The container stays private, needs the key and uses TLS.
2. Proper hardening (not done): Function App VNet integration (Flex Consumption needs a subnet delegated to `Microsoft.App/environments`, minimum /27) plus a private endpoint for blob and for Postgres, then selected networks only. A private endpoint costs about $7/month each.
3. Functions admin isolation blocks Code + Test Test/Run for timer functions with 403 Forbidden. The scheduled timer does not use `/admin`.
4. Flex Consumption has no Kudu / Advanced Tools. The deployment zip is found via Deployment settings -> Application package location (storage account + container).
5. Timer trigger uses NCRONTAB with 6 fields (second minute hour day month weekday). `0 0 0 1 * *` = 00:00 UTC on the 1st of every month (02:00 in South Africa). The Functions platform keeps the timer; the app sleeps (scale to zero) between runs.
6. Each Code + Test -> Test/Run advances one month: clicking twice loaded 2017-10-31, then 2017-11-30. The next manual run loads 2017-12-31.
7. App settings on Azure are environment variables; the local `data/.env` file does not exist there. `run_batch_load.py` reads environment variables first, `data/.env` second.
8. When querying from VS Code PostgreSQL extension: SSL Mode must be Require and the database must be `olist-source-db` (not `postgres`). Without SSL Azure returns a `no pg_hba.conf entry ... no encryption` error.

## Local environment (the PC)

- Windows, Python 3.14 (`python`). Installed Python packages: `pg8000` 1.31.8, `azure-functions` 2.4.0, `azure-storage-blob` 12.31.1. `psycopg` was tried and removed (its DLL was blocked by Windows Application Control).
- VS Code opens the repo root. `olist_operations/.venv` exists (created by the Azure Functions extension); it is gitignored.
- `data/.env` exists (gitignored) and has the 6 settings. Because it exists, any local run of `run_batch_load.py` goes to Azure (Blob + PostgreSQL). Rename the file to run against SQLite + local CSV folder.
- `data/local_operational.db` (SQLite) is at 2017-09-30 and is only the offline dev copy.
- `olist__data/` holds the 9 raw CSV files (local only, not in git).
- Azure Data: VS Code PostgreSQL extension works when SSL Mode = Require and database = `olist-source-db`.

## Git

- Branch `dev`, pushed to origin. Working tree clean. `dev` is 4 commits ahead of `main`.
- Latest commits on `dev`:
  - `98408b3` Add local operations engine MVP: CSV upload and monthly batch loads
  - `e3d771c` Add Azure operations engine: Blob -> Azure Function -> PostgreSQL
  - `fbb87c8` Rewrite README in plain English and align docs with scope (seller acquisition dataset removed everywhere)
  - `e8b1d92` README: explain clearly that the source simulation is monthly, not real time
- PR link to merge `dev` into `main`: https://github.com/LamelK/olist-ecommerce-fabric-pipeline/compare/main...dev (not opened yet).
- `data/`, `olist__data/`, `.venv` and `.env` are gitignored and stay local.

## Fabric phase - in progress

Where we are in Fabric (end of 2026-12-19):

**Built in the workspace `olist-ecommerce-fabric`:**

- Lakehouse `olist_lakehouse`. PostgreSQL connection to `olist-source-db` (SSL = Require).
- Pipeline `pl_olist_ingest`:
  - Pipeline parameters: `previous_cutoff` = `2017-10-31`, `current_cutoff` = `2017-11-30`, `table_names` = 7 tables with `updated_at`.
  - `LookupConfig` activity reads the `load_config` Delta table (8 rows: `table_name`, `load_type`, `filter_column`). It exists but the loop does **not** use it yet (see below).
  - `ForEachTable` loops over `@pipeline().parameters.table_names`, sequential, and contains `CopyTable`.
  - `CopyTable` (inside the loop): source in **Query** mode:
    `SELECT * FROM @{item()} WHERE updated_at > '@{pipeline().parameters.previous_cutoff}' AND updated_at <= '@{pipeline().parameters.current_cutoff}'`
    Destination: Root folder **Files**, folder path `bronze/cutoff=@{pipeline().parameters.current_cutoff}/@{item()}`, file `@{item()}.parquet`, Parquet, Overwrite.
  - `CopyCategoryTranslations` (outside the loop): `SELECT * FROM public.category_translations`, same folder style under `category_translations`, full copy, Overwrite.
  - **The pipeline ran green** and copied cutoff 2017-11-30 into `Files/bronze/cutoff=2017-11-30/<table>/`.
  - The first run failed on `category_translations` with `42703: column "updated_at" does not exist` (it was in `table_names`). Fix was to take it out of the loop and copy it separately.
- Notebook `setup_load_config` created and ran: writes the `load_config` Delta table to `Tables` (8 rows).
- SQL analytics endpoint of the lakehouse works (it is the T-SQL query engine of the lakehouse). It only sees registered tables: `load_config`, not the Bronze Parquet folders.

**Next time (in order):**

1. Check the second run did not duplicate files: open `Files/bronze/cutoff=2017-11-30/orders/`. Expect **one** file, about 9,100 rows (7,544 new + 1,560 updated). Same one file per table folder. Then check `category_translations` (71 rows).
2. Querying Bronze: a Spark notebook is the only way to read the raw Parquet now. The SQL endpoint needs Delta tables. Next step: register Bronze as Delta tables, e.g. in a notebook:
   `spark.read.parquet("Files/bronze/cutoff=2017-11-30/<table>").write.mode("overwrite").format("delta").saveAsTable("bronze_<table>")`
   (add `cutoff_date` as a column if we want all cutoffs in one table: read `Files/bronze/cutoff=*/<table>` and use Spark partition discovery). Then `SELECT * FROM bronze_orders` works in SQL.
3. The metadata table `load_config` is built but not wired in. The simple version won (the user found the Lookup + If Condition + metadata route too tedious for tonight). To finish metadata-driven later: set `ForEachTable` Items to `@activity('LookupConfig').output.value`, use `item().table_name` / `item().load_type`, add an **If Condition** inside the loop (`incremental` -> filtered copy, `full` -> `SELECT *`). The metadata table is ready for that.
4. Watermark / run log (control table), Silver notebook (clean + dedupe + DQ checks from `docs/source-matching-validation.md` section 4), Gold star schema with Delta MERGE by `order_id`, external sources (IPCA, holidays), Power BI.
5. Fabric capacity: a trial has a very small Spark pool. First notebook run gave **HTTP 430 TooManyRequestsForCapacity**. Cancelling a stuck job in Monitoring hub and waiting a minute, then Run again, fixed it. Copy activities do not use Spark.
6. The Postgres password was visible in the editor selection and chat on 2026-12-19. Consider resetting it (Postgres -> Reset password), then update `data/.env` and the Function App setting. Never write it in notes or notebooks.
7. Fabric items live in Fabric, not in git. Repo changes so far are docs only.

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
7. Optional later: budget alert on the subscription; delete `rg-olist-ecommerce-ops` when the demo is over; re-enable admin isolation; rotate the Postgres password.

Expected effort: the data is small (about 40k orders), so Fabric jobs will be fast. The time will go into learning the Fabric UI and the Silver/Gold modelling. Similar effort to the ops engine (a few sessions, not one afternoon).

## If something looks off next time

- Local run says timeout / cannot connect to Postgres: the home IP probably changed. Add the current IP in Postgres -> Networking -> Firewall rules.
- Function Test/Run gives 403: Functions admin isolation is back On. Set it to Off in Function App -> Configuration -> General settings.
- Portal Functions page times out or deploy says "Failed to get status of deployment": check the storage account networking is still "Enable from all networks" (Function reads its code package from blob with its own identity).
- Fabric source asks for a table only: switch the source to **Query** mode to use the `updated_at` filter.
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

`run_batch_load.py` picks the target from the settings: `PG*` set -> Azure PostgreSQL, missing -> local SQLite; `AZURE_STORAGE_CONNECTION_STRING` set -> Azure Blob, missing -> local folder. To run fully offline, rename `data\.env`.