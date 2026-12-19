# Olist E-Commerce Data Pipeline (Microsoft Fabric)

This is an end-to-end data engineering portfolio project. It takes a historical
e-commerce export and turns it into a proper data pipeline: a simulated live
source database, monthly incremental loads, a Fabric lakehouse
(Bronze -> Silver -> Gold), and a Power BI report on top.

> **Status:** Source validation complete. The operations engine is live on Azure (Blob -> Azure Function -> Azure PostgreSQL) and loaded through 2017-11-30. The Fabric layer (Bronze -> Silver -> Gold) is next.

---

## Overview

**The data.** Olist is a Brazilian online shopping mall (a marketplace). Shops
(sellers) sell products to customers through Olist. Kaggle published a
historical export of the mall's records: orders, order items, payments,
reviews, products, sellers, customers, geolocation and product categories. It
covers September 2016 to October 2018 and has about 99,000 orders.

**The problem.** That export is a static file. It shows the final state of
every order, not how the records changed over time. A real data pipeline
usually starts from an operational database, a system that is always the
"current state" of the business and changes every day.

**What we do about it.** We cannot wait for a live shop, so we simulate one:

> **Why monthly, not real time.** In a real shop the database changes every
> second: orders are placed, paid, shipped and delivered whenever it happens.
> We cannot rebuild that exact day-to-day activity from a static export. So the
> simulation moves in **monthly increments**: each run shows the database as it
> looked at the end of that month. A change appears in the month where its real
> timestamp falls. It is a close approximation of a live source, not a true
> real-time feed.

1. **Operations engine (Azure).** Reads the CSV files from Azure Blob storage
   and rebuilds the operational database on Azure PostgreSQL as it would have
   looked on a chosen date (the cutoff date), using the real timestamps in
   the records. It starts with a baseline: everything up to 30 June 2017
   (about 6 months of orders). After that it moves forward one month at a
   time. Each monthly run inserts new rows (new orders) and updates changed
   rows in place (for example an order that moved from shipped to delivered).
   The database holds only the current state, just like a real shop database.
   The engine runs as an Azure Function on a monthly timer.
2. **Incremental extraction (Fabric).** Each month the Fabric pipeline reads
   what changed in PostgreSQL since the previous month
   (`updated_at > previous_cutoff AND updated_at <= current_cutoff`) and
   lands it in the lakehouse **Bronze** layer. The operational database
   overwrites rows, so Bronze is where history is kept: every extract adds a
   new snapshot (partition) with all past changes.
3. **Silver and Gold (Fabric).** Silver cleans and validates the data. Gold
   models it as a star schema that is ready for reporting.
4. **Two extra sources (for business context).** Brazil's monthly inflation
   index (IBGE IPCA) and Brazilian national public holidays (Nager.Date API).
   They are loaded straight to Bronze, because they do not depend on the
   monthly replay. They let us compare nominal vs inflation adjusted sales,
   and check how orders behave around public holidays.

**The end result.** A Power BI report on the Gold layer that answers:

- How did nominal vs inflation-adjusted sales change over time?
- Do order volumes and delivery performance differ around national public holidays?

---

## Architecture

```text
Azure Blob Storage / ADLS Gen2  (olistdata / container olist-raw, original Olist CSVs)
        │
        ▼
Azure Function  olist-operations-engine  (monthly timer, Python)
   olist_operations/run_batch_load.py  - parameterised monthly as-of load (cut-off D)
        │  INSERT new orders / UPDATE changed orders in place
        ▼
Azure Database for PostgreSQL Flexible Server  (olist-source-db, external)
        │  Fabric Copy Activity - incremental extraction (Fabric phase, next):
        │  updated_at > previous_cutoff AND updated_at <= current_cutoff
        ▼
Fabric Lakehouse (Delta tables)
   Bronze  ->  Silver  ->  Gold (Delta MERGE by order_id)
        ▼
Power BI

Independent of the Olist replay (loaded directly to Bronze):
   IBGE IPCA API (inflation) · Nager.Date API (public holidays)
```

| Component | Role |
|---|---|
| Azure Blob Storage / ADLS Gen2 | Original Olist CSV storage (`olistdata`, container `olist-raw`) |
| Azure Function `olist-operations-engine` (Flex Consumption, Python) | Monthly timer (00:00 UTC on the 1st) runs `olist_operations/run_batch_load.py`: reads the original CSVs from Blob, rebuilds the as-of state, applies inserts/updates to PostgreSQL |
| Azure Database for PostgreSQL Flexible Server | External simulated operational database (`olist-source-db`) |
| Fabric Data Factory Pipeline | Orchestration per monthly cut-off (Fabric phase) |
| Fabric Copy Activity | Incremental extraction from PostgreSQL (Fabric phase) |
| Fabric Lakehouse | Bronze, Silver, Gold (Delta) |
| Delta MERGE | Gold upserts by `order_id` |
| External sources: IBGE IPCA API, Nager.Date API | Loaded directly to Bronze, independent of the monthly replay |
| Power BI | Reporting |

Secrets are never committed: locally they live in `data/.env` (gitignored); in Azure they live in the Function App application settings (Key Vault in production).

---

## Source simulation: as-of snapshots

Olist is a static historical export, so the PostgreSQL source is rebuilt as the marketplace would have looked on a cut-off date **D**, using only real timestamps.

**Monthly, not real time.** A real operational database changes day by day. Exact day-to-day activity cannot be rebuilt from a static export, so the engine moves in monthly steps: every cutoff is the last day of a month, and the database is rebuilt as it would have looked on that day. A change shows up in the month where its real timestamp falls. For example, an order purchased in June and delivered in July is inserted by the June run (status approved/shipped), then updated to delivered by the July run.

- An order exists at D if `order_purchase_timestamp <= D`.
- Status at D follows the milestone hierarchy: **delivered** (customer delivery date ≤ D) → **shipped** (carrier date ≤ D) → **approved** (approval date ≤ D) → **created**.
- `created_at` = original purchase timestamp; `updated_at` = latest real milestone timestamp observed at D.
- Newly visible orders are inserted; existing orders are updated only when their reconstructed state changes.
- Missing timestamps are preserved as NULL; final Olist status is preserved separately; `canceled` / `unavailable` timing is marked unreconstructable where it cannot be established.

**Measured snapshots:** the engine starts with a baseline at 30 Jun 2017 (~6 months of orders), then moves one month at a time. Insert and update counts come from the data itself, never hardcoded:

| # | Cutoff | Type | Orders inserted | Orders updated |
|---|---|---|---:|---:|
| 1 | 2017-06-30 | first_load (baseline) | 14,940 | 0 |
| 2 | 2017-07-31 | monthly | 4,026 | 1,053 |
| 3 | 2017-08-31 | monthly | 4,331 | 1,466 |
| 4 | 2017-09-30 | monthly | 4,285 | 1,390 |
| 5 | 2017-10-31 | monthly (Azure Function) | 4,631 | 1,575 |
| 6 | 2017-11-30 | monthly (Azure Function) | 7,544 | 1,560 |

Re-running a cutoff writes 0 rows. Idempotency was tested for 2017-09-30 on SQLite and on Azure PostgreSQL.

This is an approximation of historical source availability, not Olist's actual database change history.

---

## Operations engine (Azure Blob → Azure PostgreSQL)

The external operational database is rebuilt month by month by the code in
[`olist_operations/`](olist_operations/README.md).

```text
Azure Blob container "olist-raw" (Olist CSVs)
        │
        ▼
olist_operations/run_batch_load.py   (baseline load, then monthly increments)
        │  new rows inserted, changed rows overwritten in place
        ▼
Azure PostgreSQL  "olist-source-db"  (current state of the marketplace)
        │
        ▼
Fabric lakehouse (later): monthly incremental extracts keep history
```

**How it runs in Azure**

- **Function App `olist-operations-engine`**: Flex Consumption, Linux, South Africa North, Python.
- **Function `monthly_ops_load`**: timer `0 0 0 1 * *` = 00:00 UTC on the 1st of every month. It calls `run_batch_load(None)`, which reads the last successful cutoff from `load_runs` and loads the end of the next month (after 2017-11-30, the next run loads 2017-12-31).
- **Application settings** (Function App -> Configuration -> Application settings): `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING`.
- **Manual run**: Function -> monthly_ops_load -> Code + Test -> Test/Run. This needs "Functions admin isolation" = Off (Configuration -> General settings); when it is On the portal test returns 403 Forbidden. The timer itself works either way.
- **Loaded so far in Azure PostgreSQL**: 2017-06-30 (baseline), 2017-07-31, 2017-08-31, 2017-09-30, 2017-10-31 and 2017-11-30. The last two were loaded by the Azure Function. The database now holds 39,757 orders.

**Where the script reads from and writes to**

- **Source CSVs:** Azure Blob container `olist-raw` when `AZURE_STORAGE_CONNECTION_STRING` is set; otherwise the local `data/blob/olist-raw/` folder (`python olist_operations/upload_csvs.py` copies `olist__data/` there for offline runs).
- **Target database:** Azure PostgreSQL (`olist-source-db`) when the `PG*` settings are set; otherwise the local SQLite file `data/local_operational.db`.
- **Settings:** environment variables first (Azure Function application settings), then `data/.env` (local runs).

**What a run does**

Each run rebuilds the as-of state for the cutoff and writes only the differences: new rows are inserted, changed rows (order status, review answer) are updated in place, everything else is left alone. There are no version rows and no duplicate rows in the operational tables. Counts per run are recorded in `load_runs`; re-running a cutoff writes 0 rows.

Schema and ERD: [docs/local-db-schema.md](docs/local-db-schema.md)

- **First-seen dates:** customers, sellers and products have no registration date in the Olist files; their `created_at` is the day of their first order/item (the earliest real timestamp available).
- **Trade-off:** simulation, not real-time. Rows change only when their real timestamp falls inside the batch's month. Cancelled/unavailable orders have no cancel timestamp; `final_status` keeps the original Olist status.
- **Not loaded:** `olist_geolocation_dataset.csv` is copied to blob but not mapped (no order timestamp; lookup data for Bronze/Silver).
- **Storage firewall note:** the storage account `olistdata` allows public network access from all networks. The container is still private, needs the key and only accepts TLS. With "selected networks + my IP" the Function could not read its own deployment package, and the Functions list in the portal timed out. Production hardening would be Function VNet integration plus private endpoints.

---

## Incremental ingestion

Control table fields: `pipeline_name`, `last_successful_cutoff`, `current_run_cutoff`, `run_status`, `records_extracted`, `records_inserted`, `records_updated`, `run_started_at`, `run_completed_at`.

- Watermark = previous successful cut-off.
- Extract: `updated_at > previous_cutoff AND updated_at <= current_cutoff` (UTC, exact month boundaries).
- Watermark advances only after all required processing succeeds.
- Re-running a batch must pick up 0 changed rows (idempotency).

**Orchestration sequence:** receive cut-off → snapshot generator → update PostgreSQL → incremental extraction → Bronze → Silver → Gold MERGE → record metrics → advance watermark.

---

## Data sources

| # | Source | Type | Join key | Link |
|---|---|---|---|---|
| 1 | **Olist E-Commerce** (9 CSVs) | Relational tables, simulated operational DB | internal PK/FK (`order_id`, `product_id`, `seller_id`, `customer_id`) | https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce |
| 2 | **IBGE IPCA** (SIDRA table 1737, variable 2266) | REST API, monthly | year-month → order date | https://sidra.ibge.gov.br/tabela/1737 |
| 3 | **Nager.Date** | REST API, yearly | country + calendar date | https://date.nager.at/ |

Sources 2 and 3 are independent of the Olist monthly replay and loaded directly to Bronze.

---

## Validated source matching (measured before build)

| Join | Result |
|---|---|
| IBGE IPCA → order months | 25 / 25 covered (100%); 26 months fetched, 0 nulls |
| Nager.Date → order dates | 100% date coverage; **2,029 orders (2.04%)** on national public holidays after filtering to `global == true` AND `types` contains `Public` (excludes Carnival and the São Paulo-only 9 July holiday) |
| Olist internal keys | 99,441 unique `order_id`; 0 orphan order items; 3,095 sellers all have sales |

**Coverage notes:**

- Olist's usable mass for trend analysis is **Jan 2017 → Aug 2018** (Nov 2016 has zero orders; boundary months have 0–4 orders).
- Olist is historical data (2016–2018), not live transactions.

Full evidence: [docs/source-matching-validation.md](docs/source-matching-validation.md)

---

## Repository structure

```text
olist-ecommerce-fabric-pipeline/
├── olist_operations/                     # the external operations engine (runs on Azure)
│   ├── README.md                         # how the engine works: baseline, then monthly increments
│   ├── run_batch_load.py                 # monthly as-of load: CSV (Azure Blob) -> Azure PostgreSQL
│   ├── function_app.py                   # Azure Function timer trigger: monthly_ops_load
│   ├── upload_csvs.py                    # copy CSVs to the local blob folder (offline runs)
│   ├── host.json
│   └── requirements.txt
├── docs/
│   ├── local-db-schema.md                # database schema and ERD (9 tables)
│   ├── progress-notes.md                 # current state, decisions, next steps
│   ├── working-preferences.md            # how we work on this repo
│   └── source-matching-validation.md     # row-level source match validation
├── .gitignore
└── README.md
```

Only on the local machine (gitignored, not in the repo): `olist__data/` (the raw CSV files) and
`data/` (local SQLite file, local blob copy and `.env`).

Fabric phase folders (notebooks, sql, architecture, screenshots) are added when that stage starts.

---

## Status / roadmap

- [x] Source selection and row-level match validation
- [x] Architecture approved (as-of snapshot simulation, external PostgreSQL, Fabric medallion)
- [x] Provision Azure storage and PostgreSQL Flexible Server
- [x] Build and test the operations engine (baseline 2017-06-30, then monthly increments)
- [x] Deploy the operations engine as an Azure Function with a monthly timer
- [ ] Bronze ingestion + incremental extraction + watermark control table
- [ ] Silver transformations + data-quality checks
- [ ] Gold star-schema model with Delta MERGE
- [ ] Fabric Data Factory orchestration + run logging
- [ ] Integrate IBGE IPCA and Nager.Date
- [ ] Power BI report
- [ ] Architecture diagram, screenshots and walkthrough

---

## Important modelling considerations

- Define the grain of every fact table before joining: order items are item-per-order grain; payments and reviews can be many-per-order. Facts stay separate; dimensions are shared, so there is no fan-out and no duplicated revenue.
- IPCA and holiday flags are joined through `DimDate` (month / date grain).
- Inflation-adjusted sales are an estimate using the national IPCA index with a documented base month. They are not a measure of individual purchasing power.
- Never modify original source data merely to make it appear clean. Preserve raw values, identify anomalies, document exclusions.
- Gold represents the latest state; historical extracts are retained in Bronze. SCD Type 2 only where justified.

---

## Data attribution

- Olist Brazilian E-Commerce dataset - Olist (Kaggle)
- IPCA - Instituto Brasileiro de Geografia e Estatística (IBGE), SIDRA
- Public holidays - Nager.Date (https://date.nager.at/)