# Progress notes - where we are (updated 2026-12-24)

Read this first when continuing the work in a new chat. Then read [README.md](../README.md) and
[working-preferences.md](working-preferences.md) (working rules: simple English, no em dashes,
no repo bloat, ask before adding files).

## How to continue in a new chat (short version)

- We finished the **operations engine** phase on 2026-12-19. The next phase is **Fabric**.
- GitHub branch `dev` is up to date. Working tree should be clean.
- Azure: resource group `rg-olist-ecommerce-ops`, South Africa North. Storage `olistdata`, Postgres `olist-source-db`. **No Azure Function**: the Function App was deleted on 2026-12-20, the operations engine is run from the PC with the Python script.
- Azure PostgreSQL is the "external source" that the Fabric pipeline reads from. Its `public` schema was wiped on 2026-12-20 to start again: run the baseline first.
- Local `.env` in the **project root** (gitignored) has the 6 settings: `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING`. Moved from `data/.env` on 2026-12-20 (the script now reads `PROJECT_ROOT/.env`).
- The user has a **Fabric trial** (registered with an Azure-created user).
- Fabric: workspace `olist-ecommerce-fabric` and lakehouse `olist_lakehouse` are created. A PostgreSQL connection to `olist-source-db` was made (SSL must be Require).
- **Source schema is now `olist`** (not `public`), changed 2026-12-21. The script runs `SET search_path TO olist, public` on every connection.
- Source: restarted from baseline again on 2026-12-22. Current source max = `2017-09-30` (27,582 orders). Replay rule: first run with `--cutoff 2017-06-30`, then one month at a time with no cutoff.
- **Bronze pipeline `pl_olist_ingest`:** two lookups (watermark from `pipeline_control`, source date from PostgreSQL `olist.load_runs`), ForEach copy of 7 tables + full `category_translations`, `fetchipca` monthly notebook, then the Parquet to Bronze notebook (8 Delta tables + `bronze.ipca`), then a Stored procedure activity calls `dbo.usp_update_bronze_watermark` to advance the Warehouse watermark. **No dates are typed in Fabric.**
- Bronze files: `olist_lakehouse/Files/bronze/load_date=<date>/<table>/`, Parquet, Overwrite, plus `load_date=<date>/ipca.json`. Current Bronze partitions: `2017-06-30`, `2017-07-31`, `2017-08-31`, `2017-09-30` (8 Olist Delta tables + `bronze.ipca` in the `bronze` schema). IPCA JSON exists only for `2017-06-30` and `2017-09-30`; July and August were not backfilled by choice.
- **Silver and Gold are built together with dbt in a Fabric notebook** using `dbt-fabric` in the Warehouse `olist_warehouse` (`silver` and `gold` schemas): one project, 17 models and 33 dbt tests, `PASS=50`. Current state at `2017-09-30`: orders 27,582, order_items 30,939, order_payments 29,253, order_reviews 25,868, customers 27,582, sellers 1,384, products 11,562, category_translations 71, IPCA 2 rows (`2017-06`, `2017-09`). The old lakehouse `silver` schema and old PySpark Silver notebook were removed.
- **Power BI MVP working in Desktop:** `powerbi/OlistSales.pbip` is a PBIP with a DirectQuery semantic model over six `gold` tables, 5 relationships, 5 measures, and one `Sales Overview` page with 4 cards and 3 charts. The model opens after a one-time SQL Server connection using **Organizational account** with the Fabric work account. Credentials stay on the PC and are not stored in the repo. The report uses enhanced PBIR under `OlistSales.Report/definition`; the old single-file legacy layout was ignored by Desktop. User confirmed the report is working. Next: save a `.pbix` in `powerbi/` if wanted, then publish if needed.
- **Power BI redesign (2026-12-25):** the model uses 9 Gold tables and 12 measures. The report is now one consolidated **Overview** page (the Customers and Payments & Reviews pages were removed): 6 KPI cards (total revenue, total orders, average order value, average delivery days, unique customers, revenue per customer), Revenue Trend line chart, Top 10 Customers by Revenue table, Revenue by State bar chart, and Orders by Final Status column chart. Revenue by day of week and the payment/review visuals were dropped. Money measures use `R$ #,0.00`, all charts have axis titles, and orders use `final_status`. Top customers are grouped by `customer_unique_id` with a visual Top 10 filter on `Total Revenue`. A custom theme `StaticResources/RegisteredResources/OlistTheme.json` gives a light page background with white rounded cards and a navy/teal palette. IPCA remains in the model as `Latest IPCA Index` but is not on the page.
- **Next:** save or publish the report, finish the dbt pipeline automation (`pl_olist_dbt_build` triggered after Bronze), then Nager.Date holidays.
- **Order status clarification (documented in `docs/local-db-schema.md`):** the Olist CSV has one status column, `order_status`. Source `orders` has two: `final_status` is the copied CSV outcome including canceled/unavailable, and `status` is our simulated lifecycle state rebuilt from milestone timestamps as of the cutoff. Gold `fact_orders` carries both. Use `final_status` for business outcomes; use `status` only for simulated lifecycle. The report's orders chart now uses `final_status`.

## 2026-12-24: dbt Silver fixed, merge bug found, notebook fallback built

- **Fabric native dbt job ran Silver end-to-end** (adapter `dbt-fabricspark`, lakehouse `olist_lakehouse`, schema `silver`): 8 models + tests green on the first run (baseline 14,940 orders).
- **GitHub connector gotcha:** the native dbt job's GitHub connection kept failing with `Failed to download dbt project ... Status: NotFound` even with a valid classic PAT and a public repo (even `dbt-labs/jaffle-shop-classic` failed identically). It started working after switching to a **fine-grained** PAT. The docs say "classic only", but this tenant accepted fine-grained. Keep the fine-grained token. Also: threads must be 1 on the F4 trial (HTTP 430 otherwise), and model selection goes in the Select field (`path:dbt/models/silver`), NOT as a named selector.
- **dbt-fabricspark merge bug (the big one):** `incremental_strategy='merge'` silently falls back to `append` unless `file_format='delta'` is set. Symptom: the second run duplicated rows (orders 14,940 -> 20,137; category_translations 71 -> 142 and its `unique` test failed). Fix: added `file_format='delta'` AND a `ROW_NUMBER()` dedup (latest `load_date` per unique key) to all 8 Silver models so full refresh is also correct. Commit `a510e7c` on `dev`.
- **Full refresh vs incremental:** full refresh = drop + rebuild (runs the dedup); incremental = merge only new `load_date` partitions (partition pruning, no full rescan). Both paths now give the same result.
- **Bronze is natively partitioned by `load_date`** (verified: `DESCRIBE DETAIL` shows `partitionColumns=[load_date]`; `SHOW PARTITIONS` shows `2017-06-30` and `2017-07-31`). 8 Delta tables in the `bronze` schema.
- **Notebook fallback built and verified:** run dbt Core inside a Fabric notebook instead of the native dbt job. Setup: `%pip install dbt-core dbt-fabricspark` (the notebook runtime already has PySpark, so the `[spark]` extra is not needed); download the `dev` branch zip from GitHub and extract it to `/tmp`; write `/tmp/profiles.yml`; run `dbtRunner().invoke(...)` with `--project-dir`, `--profiles-dir /tmp`, and `--select path:dbt/models/silver`.
- **Profile that works:** `type: fabricspark`, `method: session`, `lakehouse: olist_lakehouse`, `schema: silver`, `authentication: fabric_notebook`, `threads: 1`, and `spark_config: name: dbt-olist-silver`. Missing `spark_config.name` fails before any model runs with `Missing required key: name`.
- **Notebook Silver run result (2026-12-24):** full refresh (`--full-refresh`) created all 8 models and passed 15 tests, `PASS=23`. Rerunning without `--full-refresh` left every count unchanged, so the incremental merge is idempotent. Counts: orders 18,966, order_items 21,198, order_payments 20,187, order_reviews 17,166, customers 18,966, sellers 1,128, products 8,461, category_translations 71.
- **dbt 1.12 deprecation fix:** `relationships` test arguments in `dbt/models/silver/silver.yml` are nested under `arguments:`, which removes the `MissingArgumentsPropertyInGenericTestDeprecation` warning.
- **Silver expected counts** (source at `2017-07-31`): orders 18,966, category_translations 71; baseline was 14,940 orders at `2017-06-30`.
- **Later on 2026-12-24: moved Silver and Gold into the Warehouse with one dbt project.** `dbt-fabric` (not `dbt-fabricspark`) now builds both layers in `olist_warehouse`. Environment `env_olist_dbt` holds `dbt-core 1.12.8` and `dbt-fabric 1.12.0`. Profile uses `type: fabric`, `server` and `database` from the Warehouse SQL connection string, `schema: silver`, `authentication: fabricnotebook`, `threads: 1`. The notebook downloads the `dev` zip to `/tmp`, writes `/tmp/profiles.yml`, and runs `dbt build` without `--full-refresh` for normal monthly runs. It needs no parameters because each Silver model uses `MAX(load_date)` from its own Warehouse table as the watermark.
- **dbt changes for the migration:** all 8 Silver models were rewritten in T-SQL for `dbt-fabric` (no `file_format`, `TO_TIMESTAMP` became `TRY_CONVERT(DATETIME2(6), ...)`, `INITCAP` replaced, `SYSUTCDATETIME()` cast to `DATETIME2(6)` because Warehouse rejects precision 7). `dbt/macros/generate_schema_name.sql` makes custom schemas exact (`silver`, `gold`) instead of `silver_silver` and `silver_gold`. Gold models use `ref()` to Silver models. `gold.dim_date` casts `DATENAME` outputs to `VARCHAR`. Stale `dbt/models/sources/silver.yml` and the old `source('silver', ...)` call were removed. Commits `b558d0d`, `0f5351e`, `03ffbb3`, `c9527be`, `619e524`.
- **Cleanup done:** dropped the accidental Warehouse schemas `silver_silver` and `silver_gold`, dropped old lakehouse `silver` tables, removed old `nb_silver` and other obsolete notebooks. Keep `olist_lakehouse` `bronze` and `Files/bronze`, Warehouse `olist_warehouse` `silver`, `gold`, `dbo.pipeline_control`, `pl_olist_ingest`, `fetchipca`, the Parquet to Bronze notebook, and the current dbt notebook.
- **Copy overlap fix:** the Bronze copy query now starts at `addDays(last_successful_fabric_load_date, 1)` so months do not overlap. The existing `2017-08-31` partition still has the 208-row overlap from the old query; Silver dedup handles it.
- **IPCA wired:** `fetchipca` is a monthly notebook in `pl_olist_ingest` with parameter cell `cutoff`; the workbook pulls IBGE SIDRA table 1737 variable 2266 and writes `Files/bronze/load_date=<cutoff>/ipca.json`. The Parquet to Bronze notebook has an appended `merge_ipca_batch` block that reads `ipca.json` and maintains `bronze.ipca` (month, ipca_index, load_date) with control rows in `control.bronze_batches`. New dbt model `dbt/models/silver/ipca.sql` dedups by month; `gold.dim_ipca` is enabled again with `ref('ipca')`. Only June and September 2017 were loaded; July and August were intentionally not backfilled.
- **2026-12-24 16:43 verification at source cutoff 2017-09-30:** `pipeline_control` watermark `2017-09-30`; Silver and Gold counts matched exactly: customers 27,582, sellers 1,384, products 11,562, orders 27,582, order_items 30,939, order_payments 29,253, order_reviews 25,868, ipca 2. `dbt build` passed 50 total steps.
- **Power BI PBIP (2026-12-24):** generated `powerbi/OlistSales.pbip`, plus `OlistSales.SemanticModel` (TMDL, DirectQuery to `olist_warehouse` `gold` schema) and `OlistSales.Report` (one `Sales Overview` page). It has 4 cards, revenue line chart by `dim_date[full_date]`, orders by status, and item value by category. Measures: Total Revenue, Total Orders, Avg Order Value, Avg Delivery Days, Total Item Value. **PBIP authentication:** Power BI Desktop opened the model but every table failed with `Microsoft SQL: Integrated Security not supported`. Adding `[Authentication="Organizational"]` inside `Sql.Database(...)` is invalid in the M engine and was reverted. Plain `Sql.Database(FabricServer, FabricDatabase)` is correct. A fresh PC first needs **Home -> Get data -> SQL Server** with the Warehouse endpoint, database `olist_warehouse`, **DirectQuery**, and **Organizational account** using the same Microsoft 365 work account already signed into Desktop. After that one-time connection the generated PBIP loads the six-table model. Credentials are local only. The initial handcrafted legacy report (`OlistSales.Report/report.json`) was ignored by Desktop. It was replaced with enhanced PBIR: `.platform`, `definition/version.json`, `definition/report.json`, `definition/pages/pages.json`, a page folder, and one `visual.json` per visual. The model source remains plain `Sql.Database(FabricServer, FabricDatabase)`. User confirmed the report visuals are working. Not included: IPCA and holidays.
- **Still open:** save a `.pbix` in `powerbi/` and optionally publish, verify the consolidated Overview page in Power BI Desktop, dbt pipeline automation (`pl_olist_dbt_build` after `pl_olist_ingest`), Nager.Date holidays, final docs and README cleanup.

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

Where we are in Fabric (updated 2026-12-22): Bronze and Silver built and verified (with schemas and DQ); Gold is next.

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

**Changes on 2026-12-22:**

- Lakehouse schemas turned on for `olist_lakehouse`. Silver tables moved from `silver_<table>` names to a `silver` schema (`silver.orders`, `silver.customers`, ...). `nb_silver` now writes `silver.<table>`, and the watermark is `silver.watermark`.
- A **Fabric Warehouse** was created for control tables now and Gold later. `pipeline_control` moved there (in `dbo`), and the Bronze `UpdateControl` notebook was replaced by a **Script activity** (T-SQL `UPDATE`). The Bronze pipeline is now Spark-free: lookups + copies + one Script. The `nb_update_watermark` notebook is unused.
  - Lesson: the Script activity cannot connect to a lakehouse (only Warehouse, SQL database, PostgreSQL, SQL Server, and similar). That is why the control table moved to the Warehouse.
  - Notebook bug to remember: `UPDATE ... WHERE pipeline_name = 'olist_ingest'` changes 0 rows if the row was recreated wrong. The seed row must exist with `pipeline_name = 'olist_ingest'`.
- **DQ assertions added to `nb_silver`** as a third cell. 29 checks, all PASS: primary keys unique + not null for all 8 tables, six foreign-key orphan checks, value sanity (money >= 0, review_score in 1..5). Results written to `silver.dq_results` with `load_date` and `checked_at`. Cleaning vs assertions: cleaning fixes form (in `clean()`), assertions check rules. Never auto-fix a failed rule; fix the source and re-run.
- Source restarted from baseline on 2026-12-22 (fresh start with the new design). Current: source, Bronze and Silver are all at `2017-06-30` (orders 14,940).
- Spark capacity: the trial is F4 = 4 capacity units = 8 Spark vCores = one Medium node. Only one notebook can run at a time; a second gets HTTP 430. `nb_silver` is the only Spark job left (Bronze is Spark-free, Gold will be T-SQL), so the workspace default pool is the starter pool (Medium, fast start). Stop idle sessions and run one Spark job at a time. A custom Small pool fits two notebooks but starts in ~3 min and is 2x slower.

**Gold layer (built 2026-12-22):**

- Home: the Fabric Warehouse, `gold` schema, built with T-SQL. Silver stays in the lakehouse; Gold reads Silver with cross-database queries (`olist_lakehouse.silver.<table>`).
- Model: star schema (fact constellation). Dimensions: `dim_customers`, `dim_sellers`, `dim_products` (category translation folded in as `category_name_english`), `dim_date`. Facts: `fact_orders`, `fact_order_items`, `fact_order_payments`, `fact_order_reviews`. Facts stay separate (items, payments, reviews are many-per-order).
- `dim_date`: one row per day, `date_key` = YYYYMMDD, plus year, quarter, month, day, weekday, weekend, and later `is_holiday` from Nager.Date. Range 2016-09-01 to 2018-10-31. A date dimension is standard Kimball practice (common, not mandatory). Zero-order months need a query that starts from `dim_date` and LEFT JOINs the fact.
- `fact_orders` gets the calculated columns: `revenue_amount` = SUM of `order_payments.payment_value`, `item_total` = SUM of `order_items.price + freight_value`, `delivery_days` = delivered - approved. The `canceled` / `unavailable` revenue rule from the validation doc applies here.
- `fact_orders` stores `order_date_key` (purchase date) pointing to `dim_date`. The other order dates (approved, shipped, delivered, estimated) stay as timestamps in the fact for now. Role-playing `dim_date` keys (approval_date_key, shipping_date_key, delivery_date_key, estimated_delivery_date_key) are the proper Kimball pattern if we later want to slice by those dates.
- Load pattern: first load was plain INSERT from Silver (cross-database three-part names). For re-runs, MERGE by key or TRUNCATE + re-INSERT (Gold rebuilds from Silver, which is already idempotent). Dimensions keyed by natural key; facts by order_id / composite keys.

**Gold schema (columns and baseline counts):**

- `dim_date(date_key INT, full_date DATE, year SMALLINT, quarter TINYINT, month TINYINT, month_name VARCHAR(20), day TINYINT, day_of_week TINYINT, day_name VARCHAR(20), is_weekend TINYINT)`. 791 rows, 2016-09-01 to 2018-10-31. `is_holiday` and `holiday_name` come later from Nager.Date.
- `dim_customers(customer_id, customer_unique_id, zip_code_prefix, city, state)`. 14,940 rows at baseline.
- `dim_sellers(seller_id, zip_code_prefix, city, state)`. 1,013 at baseline.
- `dim_products(product_id, category_name, category_name_english, name_length, description_length, photos_qty, weight_g, length_cm, height_cm, width_cm)`. 7,045 at baseline.
- `fact_orders(order_id, customer_id, order_date_key, status, final_status, approved_at, shipped_at, delivered_at, estimated_delivery_at, item_total, revenue_amount, delivery_days)`. 14,940 at baseline. `order_date_key` = created_at as YYYYMMDD. `revenue_amount` = SUM of payments, `item_total` = SUM of price + freight, `delivery_days` = delivered - approved.
- `fact_order_items(order_id, order_item_id, product_id, seller_id, price, freight_value, line_total)`. 16,679 at baseline. `line_total` = price + freight.
- `fact_order_payments(order_id, payment_sequential, payment_type, payment_installments, payment_value)`. 15,870 at baseline.
- `fact_order_reviews(review_id, order_id, review_score, comment_title, comment_message, answered_at)`. 13,663 at baseline.
- Keys: dimensions by natural key (customer_id, seller_id, product_id, date_key); facts by order_id (orders) and composite keys (items: order_id + order_item_id, payments: order_id + payment_sequential, reviews: review_id + order_id).
- Fabric Warehouse type notes: use `VARCHAR`, not `NVARCHAR` (Fabric `VARCHAR` is UTF-8, so Portuguese accents are safe). `DATETIME2` must have a precision, e.g. `DATETIME2(6)`. `VARCHAR(MAX)` is allowed (16 MB limit).
- Verified baseline (2017-06-30): total_revenue 2,461,605.22, total_items_freight 2,414,277.14. 14,939 orders have revenue, 14,743 have items, 13,097 have delivery_days. Gold counts equal Silver counts.

**dbt (started 2026-12-22):**

- A dbt project now lives in the repo under `dbt/`: `dbt_project.yml`, sources (`models/sources/silver.yml` pointing at `olist_lakehouse.silver.*` cross-database), 9 Gold models (`dim_date`, `dim_customers`, `dim_sellers`, `dim_products`, `dim_ipca`, and the 4 facts), and tests (`models/gold/gold.yml` with `unique`, `not_null`, `relationships`).
- The Gold models use `incremental` + `unique_key` (dbt writes the MERGE, so it is upsert, not truncate). `dim_date` is `table` materialized.
- Fabric adapters (verified from the dbt Job docs): `dbt-fabric` 1.10.0 for the Warehouse (T-SQL), and `dbt-fabricspark` 1.12.2 for the Lakehouse (Spark). Both are official Microsoft adapters.
- Fabric has a native **dbt Job** item (GA) with a managed runtime, so dbt Cloud is not required. Caveat: when the project comes from a GitHub repo, `dbt_project.yml` must be at the repo root. 2026-12-22: restructured so `dbt_project.yml` sits at the repo root with `model-paths: ["dbt/models"]`; the model files stay in `dbt/models/`. Now works for both the Fabric native dbt job and dbt Cloud.

**dbt architecture decision (decided 2026-12-22): Option B.**

- Option A: Silver = Spark notebook, Gold = dbt-fabric. Was working, now being replaced.
- Option B (CHOSEN): Silver = dbt-fabricspark (Spark SQL models), Gold = dbt-fabric. dbt across both layers, two adapters, two dbt jobs.
- Option C: rejected (loses Spark).
- Migration notes: rewrite `nb_silver`'s cleaning as Spark SQL dbt models; the watermark becomes dbt incremental (merge strategy, unique_key). Known obstacle: dbt-fabricspark reads and writes lakehouse Delta tables, but Bronze is raw Parquet in Files, so Bronze must be registered as Delta tables (or read via a setup step) before the Silver models can read it.

**Fabric rules we settled on:**

- Parameters: `@pipeline().parameters.X` (X must be in the Parameters tab). Variables: `@variables('X')` (X must be in the Variables tab). Never mix. In text fields (query, folder path) wrap as `@{ ... }`.
- An activity can only read another activity's output if it is a **descendant** (arrow, On success).
- Changing the destination to **Append** on re run duplicates; keep **Overwrite** for a folder.

**Next time (in order):**

- Source: current max `2017-06-30` (baseline, restarted 2026-12-22). Each next month: `python olist_operations\run_batch_load.py` (no cutoff), Run `pl_olist_ingest`, then Run `nb_silver`.
- **Next: external sources.** Fetch Nager.Date holidays (fills `dim_date.is_holiday` and `holiday_name`) and IBGE IPCA (a `dim_ipca` table for inflation-adjusted revenue). Then Power BI.
- **dbt decision:** Gold is already in dbt (`dbt/` project). Decide whether to migrate Silver to `dbt-fabricspark` (Option B in the dbt section). If yes, restructure the project so `dbt_project.yml` sits at the repo root for the Fabric native dbt job, and rewrite `nb_silver`'s cleaning as Spark SQL models.
- DQ assertions are done (29 checks in `nb_silver`, all PASS). `nb_silver` not yet wired into the pipeline (run by hand after the pipeline). If Condition and schedule trigger are still open.
- Optional later: metadata route (`load_config` + Lookup + If Condition), native Delta partitioning (dropped: data is small), schedule trigger.
- Fabric capacity: the trial is F4 = 8 Spark vCores = one Medium notebook at a time. Notebook HTTP 430 `TooManyRequestsForCapacity` = cancel a stuck job in Monitoring hub, wait a minute, run again. `nb_silver` is the only Spark job (Bronze is Spark-free, Gold will be T-SQL). Use the starter pool, run one Spark job at a time, stop idle sessions.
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