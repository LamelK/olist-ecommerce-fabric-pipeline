# dbt project

The dbt project builds both the Silver and Gold layers inside the Fabric Warehouse `olist_warehouse` using `dbt-fabric`.

- Silver models read from the Bronze Delta tables in `olist_lakehouse.bronze`.
- Gold models read from the Silver tables in `olist_warehouse.silver`.
- dbt writes Silver to the `silver` schema and Gold to the `gold` schema.
- `dbt_project.yml` sits at the repo root because Fabric dbt jobs expect it there. Model files are under `dbt/models`.

## What is inside

- `dbt/models/sources/bronze.yml` - Bronze tables in the lakehouse exposed as dbt sources.
- `dbt/models/silver/` - 9 incremental T-SQL models that clean, cast, deduplicate and merge each source table.
- `dbt/models/gold/` - 9 models that build the Gold star schema.
- `dbt/models/silver/silver.yml` - unique, not-null and relationship tests for Silver.
- `dbt/models/gold/gold.yml` - unique, not-null and relationship tests for Gold.
- `dbt/macros/generate_schema_name.sql` - makes custom schema names exact (`silver`, `gold`).

## Materialization

- Silver models are `incremental` with a `unique_key` and use MERGE.
- Most Gold models are `incremental` with a `unique_key` and use MERGE.
- `gold.dim_date` is `materialized='table'`, so it is rebuilt on every run.
- Silver uses its own per-table watermark: `MAX(load_date)` from its target table.
- Gold currently reads all Silver rows and MERGEs by key. It does not use a date watermark yet.

## Running

The Fabric child pipeline `pl_olist_dbt_build` runs `dbt build` inside the workspace after Bronze completes. `dbt build` runs all models and data tests, 9 Silver models, 9 Gold models and 33 tests. The last recorded build at cutoff `2017-09-30` completed with all models and tests passing.

The environment used by the Fabric notebook is `env_olist_dbt` with `dbt-core` and `dbt-fabric`. The profile uses `type: fabric`, `authentication: fabricnotebook` and `threads: 1`.
