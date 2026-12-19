# Progress notes - where we are (updated 2026-12-19)

Read this first when continuing the work.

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

## Git

- Branch `dev`. Everything is committed and pushed on 2026-12-19.
- `data/`, `olist__data/`, `.venv` and `.env` are gitignored and stay local.

## Next steps (Fabric phase)

1. Fabric: connect to Azure PostgreSQL `olist-source-db` as the external source.
2. Bronze: incremental extract `updated_at > previous_cutoff AND updated_at <= current_cutoff` per cutoff. Bronze keeps history: every extract is a new partition/snapshot, so all historical changes are kept there even though the operational DB overwrites rows.
3. Silver: clean, validate, data quality checks. Gold: star schema with Delta MERGE by `order_id`.
4. External sources straight to Bronze: IBGE IPCA API and Nager.Date holidays.
5. Fabric Data Factory: orchestration per cutoff, watermark control table, run logging.
6. Power BI report, architecture diagram, screenshots and walkthrough.
7. Optional later: budget alert on the subscription; delete `rg-olist-ecommerce-ops` when the demo is over; re-enable admin isolation.

## Useful commands (PowerShell, from project root)

```powershell
python olist_operations\run_batch_load.py --cutoff 2017-06-30   # baseline (fresh database only)
python olist_operations\run_batch_load.py                       # next month after last success
python olist_operations\upload_csvs.py                          # copy CSVs to local blob folder (offline)
```

`run_batch_load.py` picks the target from the settings: `PG*` set -> Azure PostgreSQL, missing -> local SQLite; `AZURE_STORAGE_CONNECTION_STRING` set -> Azure Blob, missing -> local folder. To run fully offline, rename `data\.env`.