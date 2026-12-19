# Olist operations engine

Simulates the **external operational backend database** of an online shop,
one month at a time. This is the prerequisite for the Fabric lakehouse: it
gives the pipeline a source that behaves like a live operational database
changing over time.

```text
Azure Blob container "olist-raw" (Olist CSV files)
        |
        v
olist_operations/run_batch_load.py   (baseline load, then monthly increments)
        |  new rows inserted, changed rows overwritten in place
        v
Azure PostgreSQL  "olist-source-db"  (current state of the marketplace)
        |
        v
Fabric lakehouse (later): monthly incremental extracts keep history -
Bronze partitions, snapshots and all historical changes
```

## What we are trying to do

Olist is a **static historical export** (Sep 2016 - Oct 2018). A real operational
database changes day by day: orders are created, paid, shipped, delivered as
things happen. To build and test a proper lakehouse pipeline we need a source
system that changes over time in the same way.

So this engine builds a **simulated operational database** on Azure PostgreSQL:
it starts from a baseline, then moves forward one month at a time, using only
the real timestamps in the CSVs.

The operational database only holds the **current state** - it is the source
system. History (partitions, snapshots, every historical change) is kept later
by the Fabric lakehouse, because each monthly incremental extract captures a
new snapshot in Bronze.

## How it works: baseline first, then monthly increments

1. **Baseline (first load)** - run the engine once with a cutoff some months
   into the data, e.g. `2017-06-30`. It loads everything that existed by then:
   orders purchased up to that date (~6 months of orders), with their items,
   payments, reviews, customers, sellers and products.
2. **Monthly increments** - every later run moves the cutoff forward one month
   (`2017-07-31`, `2017-08-31`, `2017-09-30`, ...). For each cutoff the engine
   rebuilds the as-of state and compares it with what is already in the database.
3. **Upsert** - only what changed is written:
   - **new row inserted** when something appears for the first time
     (e.g. a newly purchased order, a new customer, a new product);
   - **existing row overwritten in place** when its state changed
     (e.g. the same order gets shipped or delivered, a review gets answered).

There are **no version rows and no duplicate rows** in the operational tables:
an update overwrites the existing row (`UPDATE ... WHERE order_id = ...`).
One row per order, customer, seller, product, review - the current state only,
just like a real operational database.

| What happened this month | What the engine does |
|---|---|
| New order purchased | INSERT the order + its items and payment |
| Existing order reached a new milestone (shipped / delivered) | UPDATE the same order row - status, `updated_at`, milestone date |
| Review got an answer | UPDATE the same review row |
| Nothing changed | no write |

The only table that grows by one row per run is `load_runs` - the audit log of
what each batch loaded.

## Files

| File | What it does |
|---|---|
| `run_batch_load.py` | The batch load: builds the as-of state for a cutoff date and writes only the differences. Reads CSVs from Azure Blob (or the local `data/blob/olist-raw` folder when no storage connection string is set). Writes to Azure PostgreSQL when the PG* settings exist, otherwise the local SQLite file `data/local_operational.db`. |
| `upload_csvs.py` | Copies the CSVs from `olist__data/` to the local blob folder `data/blob/olist-raw/` (for offline runs). |
| `function_app.py` | Azure Function timer trigger `monthly_ops_load` (00:00 UTC on the 1st of each month) that calls `run_batch_load(None)`. |
| `host.json`, `requirements.txt` | Azure Functions configuration and packages. |

## What it simulates - and what it cannot

A real operational database changes day by day. Olist is a static historical
export, so we cannot replay exact day-to-day activity. This engine works in
**monthly increments** instead: it rebuilds the database "as of" the last day of
the month (the cutoff date), using only real timestamps from the CSVs.

What that means in practice:

- The database steps forward one month at a time - it does not run in real time.
- A change shows up in the month in which its **real timestamp** falls.
  Example: an order purchased in June and delivered in July is inserted by the
  June load (status approved/shipped), then updated to delivered by the July load.
- Nothing changes between monthly loads.
- Olist has no timestamp for `canceled` / `unavailable`, so the moment that
  happened cannot be rebuilt; `final_status` keeps the original Olist status.
- Customers, sellers and products have no registration date in the Olist files;
  their `created_at` is the day of their first order/item (first-seen date).

## Running in Azure

- **Function App**: `olist-operations-engine` (Flex Consumption, Linux, South Africa North, Python).
- **Function**: `monthly_ops_load` with timer `0 0 0 1 * *` = 00:00 UTC on the 1st of every month.
  Each run loads the end of the next month after the last successful cutoff in `load_runs`.
- **Code package**: VS Code "Azure Functions: Deploy to Function App" zips this folder and uploads it.
  Flex Consumption stores the zip in the storage account container `deployment-packages`
  (Function App -> Deployment settings -> Application package location).
- **Application settings** (Function App -> Configuration -> Application settings): the 6 settings below.
- **Manual run**: Function -> monthly_ops_load -> Code + Test -> Test/Run.
  This needs "Functions admin isolation" = Off (Configuration -> General settings). When it is On,
  the portal test returns 403 Forbidden: the portal calls the `/admin` endpoint and a timer function
  has no other URL. The timer itself works either way.
- **Loaded so far in Azure PostgreSQL**: 2017-06-30 (baseline), 2017-07-31, 2017-08-31, 2017-09-30,
  2017-10-31 and 2017-11-30. The last two were loaded by the Azure Function.

## Settings

Environment variables first (Azure Function application settings), then
`data/.env` (local runs):

`PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `AZURE_STORAGE_CONNECTION_STRING`

## Run locally (from the project root)

```powershell
python olist_operations/run_batch_load.py --cutoff 2017-06-30   # baseline (~6 months)
python olist_operations/run_batch_load.py                       # next month after the last success
```

Schema and ERD: [../docs/local-db-schema.md](../docs/local-db-schema.md)
