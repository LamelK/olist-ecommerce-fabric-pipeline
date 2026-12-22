# dbt project for the Gold layer

This dbt project builds the Gold star schema in the Fabric Warehouse.

It reads Silver tables from the lakehouse (`olist_lakehouse.silver.*`) with
cross-database three-part names, and writes the Gold tables into the
`gold` schema of the Warehouse.

## What is inside

- `models/sources/silver.yml` - the Silver tables as dbt sources.
- `models/gold/dim_*.sql` - the dimensions (SCD Type 1, incremental upsert).
- `models/gold/fact_*.sql` - the facts (incremental upsert by key).
- `models/gold/gold.yml` - dbt tests (unique, not_null, relationships).

## How to run it

dbt Core does not support Python 3.14 yet, so the easiest path is dbt Cloud.

### dbt Cloud (recommended)

1. Create a free account at https://cloud.getdbt.com.
2. Create a project and connect it to this GitHub repo.
3. Add a **Fabric** connection (the dbt-fabric adapter):
   - Server: the Warehouse SQL connection string (host is like
     `xxx.datawarehouse.fabric.microsoft.com`).
   - Database: the Warehouse name.
   - Authentication: Microsoft Entra ID (service principal or user).
4. Set the target schema to `gold` (the dbt_project.yml also sets it).
5. Create a job with commands: `dbt build` (runs models and tests).
6. Run the job. Optionally trigger it from the Fabric pipeline with the
   **dbt job** activity.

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
