# dbt project for the Gold layer

This dbt project builds the Gold star schema in the Fabric Warehouse.

It reads Silver tables from the lakehouse (`olist_lakehouse.silver.*`) with
cross-database three-part names, and writes the Gold tables into the
`gold` schema of the Warehouse.

`dbt_project.yml` sits at the repo root because the Fabric native dbt job
requires it there. The model files stay under `dbt/models/`.

## What is inside

- `dbt/models/sources/silver.yml` - the Silver tables as dbt sources.
- `dbt/models/gold/dim_*.sql` - the dimensions (SCD Type 1, incremental upsert).
- `dbt/models/gold/fact_*.sql` - the facts (incremental upsert by key).
- `dbt/models/gold/gold.yml` - dbt tests (unique, not_null, relationships).

## How to run it

The simplest path is the Fabric native dbt job, no external account needed.

### Fabric native dbt job (recommended)

1. In the workspace: New -> dbt job.
2. Connect it to this GitHub repo. Fabric needs a classic personal access
   token (PAT) for GitHub authentication.
3. Set the target: adapter Fabric Data Warehouse, your Warehouse, schema `gold`.
4. Command: `dbt build` (runs the models, then the tests).
5. Run it. Optionally trigger it from a pipeline with the dbt job activity.

### dbt Cloud (alternative)

1. Create a free account at https://cloud.getdbt.com.
2. Create a project and connect it to this GitHub repo (a subdirectory works).
3. Add a Fabric connection (dbt-fabric): server, Warehouse name, Entra auth.
4. Set the target schema to `gold`.
5. Create a job with `dbt build` and run it.

### dbt Core (later, needs Python 3.11 or 3.12)

```powershell
python -m venv .venv-dbt
.venv-dbt\Scripts\Activate.ps1
pip install dbt-fabric
```

Then create a `profiles.yml` with the Warehouse connection and run:

```powershell
dbt deps
dbt build
```

## First run note

The Gold tables may already exist from the Fabric-native setup. Before the
first dbt run, drop them so dbt creates them fresh with matching types:

```sql
DROP TABLE IF EXISTS gold.fact_order_reviews;
DROP TABLE IF EXISTS gold.fact_order_payments;
DROP TABLE IF EXISTS gold.fact_order_items;
DROP TABLE IF EXISTS gold.fact_orders;
DROP TABLE IF EXISTS gold.dim_products;
DROP TABLE IF EXISTS gold.dim_sellers;
DROP TABLE IF EXISTS gold.dim_customers;
DROP TABLE IF EXISTS gold.dim_ipca;
DROP TABLE IF EXISTS gold.dim_date;
```
