# Olist E-Commerce Data Pipeline — Microsoft Fabric

An end-to-end data engineering portfolio project that simulates an operational source system from a historical e-commerce export, incrementally ingests it into a Microsoft Fabric lakehouse, enriches it with external sources, and models it as a star schema for Power BI.

> **Status:** Architecture approved, source validation complete. Fabric implementation in progress.

---

## Overview

The central business dataset is the **Olist Brazilian E-Commerce** dataset (a historical export of a marketplace's operational database, Sep 2016 – Oct 2018). The project rebuilds the operational database **as it would have looked on a given cut-off date** using the real order timestamps, then ingests the month-to-month changes incrementally through a Bronze → Silver → Gold medallion architecture.

**Business questions:**

- How did nominal vs inflation-adjusted sales change over time?
- Do order volumes and delivery performance differ around national public holidays?
- Which marketing lead origins are associated with sellers who later sold on the marketplace?
- How do seller characteristics and marketplace activity differ across acquired seller groups?

---

## Architecture

```text
Azure Blob Storage / ADLS Gen2  (original Olist CSVs)
        │
        ▼
Fabric Notebook — parameterised monthly as-of snapshot generator (cut-off D)
        │  INSERT new orders / UPDATE changed orders
        ▼
Azure Database for PostgreSQL Flexible Server  ("olist_operational", external)
        │  Copy Activity — incremental extraction:
        │  updated_at > previous_cutoff AND updated_at <= current_cutoff
        ▼
Fabric Lakehouse (Delta tables)
   Bronze  ──►  Silver  ──►  Gold (Delta MERGE by order_id)
        ▼
Power BI

Independent of the Olist replay (loaded directly to Bronze):
   Marketing Funnel CSVs · IBGE IPCA API · Nager.Date API
```

| Component | Role |
|---|---|
| Azure Blob Storage / ADLS Gen2 | Original Olist CSV storage |
| Fabric Notebook (Python) | Monthly snapshot generator: reads original CSVs, reconstructs the as-of-cut-off state, applies inserts/updates to PostgreSQL |
| Azure Database for PostgreSQL Flexible Server | External simulated operational database |
| Fabric Data Factory Pipeline | Orchestration per monthly cut-off |
| Fabric Copy Activity | Incremental extraction from PostgreSQL |
| Fabric Lakehouse | Bronze, Silver, Gold (Delta) |
| Delta MERGE | Gold upserts by `order_id` |
| Power BI | Reporting |

Secrets are never committed: credentials live in Fabric connections / Key Vault.

---

## Source simulation: as-of snapshots

Olist is a static historical export, so the PostgreSQL source is rebuilt as the marketplace would have looked on a cut-off date **D**, using only real timestamps:

- An order exists at D if `order_purchase_timestamp <= D`.
- Status at D follows the milestone hierarchy: **delivered** (customer delivery date ≤ D) → **shipped** (carrier date ≤ D) → **approved** (approval date ≤ D) → **created**.
- `created_at` = original purchase timestamp; `updated_at` = latest real milestone timestamp observed at D.
- Newly visible orders are inserted; existing orders are updated only when their reconstructed state changes.
- Missing timestamps are preserved as NULL; final Olist status is preserved separately; `canceled` / `unavailable` timing is marked unreconstructable where it cannot be established.

**Demonstration snapshots:** 30 Jun 2017 (initial load) → 31 Jul 2017 → 31 Aug 2017 → 30 Sep 2017.

Insert/update counts emerge from the data itself — never hardcoded. Expected from a feasibility run on the real orders file: ~14,940 orders visible at the 30 Jun 2017 cut-off, then roughly 4,000 inserts and 1,000–1,500 updates per month. (Re-measured under the final rule.)

This is an approximation of historical source availability, not Olist's actual database change history.

---

## Local operations engine (MVP)

The monthly replay is tested locally before Azure, using only the Python standard library:

- **Raw CSVs** = `olist__data/` (the downloaded Olist files)
- **Blob storage** = `data/blob/olist-raw/` — `python local/upload_csvs.py` copies every CSV there
- **Operational database** = `data/local_operational.db` (SQLite)

```bash
python local/run_batch_load.py --cutoff 2017-06-30   # first load (~6 months of orders)
python local/run_batch_load.py                       # next month: 2017-07-31, then 2017-08-31 ...
```

Each run rebuilds the as-of state for the cutoff and writes only the differences. Counts per run are recorded in `load_runs`; re-running a cutoff writes 0 rows.

Schema and ERD: [docs/local-db-schema.md](docs/local-db-schema.md)

- **First-seen dates:** customers, sellers and products have no registration date in the Olist files; their `created_at` is the day of their first order/item (the earliest real timestamp available). The marketing funnel's `won_date` is not loaded into the operational DB.
- **Trade-off:** simulation, not real-time — rows change only when their real timestamp falls inside the batch's month. Cancelled/unavailable orders have no cancel timestamp; `final_status` keeps the original Olist status.
- **Not loaded:** `olist_geolocation_dataset.csv` is copied to blob but not mapped (no order timestamp; lookup data for Bronze/Silver).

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
| 2 | **Olist Marketing Funnel** (2 CSVs) | Relational tables | `seller_id` → Olist sellers; `mql_id` within funnel | https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist |
| 3 | **IBGE IPCA** (SIDRA table 1737, variable 2266) | REST API, monthly | year-month → order date | https://sidra.ibge.gov.br/tabela/1737 |
| 4 | **Nager.Date** | REST API, yearly | country + calendar date | https://date.nager.at/ |

Sources 2–4 are independent of the Olist monthly replay and loaded directly to Bronze.

---

## Validated source matching (measured before build)

| Join | Result |
|---|---|
| Marketing closed deals → Olist sellers (`seller_id`) | **380 / 842 (45.1%)** match; 462 match nothing. Matched sellers = 12.3% of the 3,095 Olist sellers; all 380 signed before their first sale (100% temporal coherence) |
| Marketing MQL → closed deals (`mql_id`) | 842 / 842 (100%); 8,000 MQLs → 842 deals = 10.5% conversion |
| IBGE IPCA → order months | 25 / 25 covered (100%); 26 months fetched, 0 nulls |
| Nager.Date → order dates | 100% date coverage; **2,029 orders (2.04%)** on national public holidays after filtering to `global == true` AND `types` contains `Public` (excludes Carnival and the São Paulo-only 9 July holiday) |
| Olist internal keys | 99,441 unique `order_id`; 0 orphan order items; 3,095 sellers all have sales |

**Coverage notes:**

- The marketing-funnel match is a **partial join**: seller-acquisition analysis is scoped to the **380 matched sellers** only; unmatched sellers are preserved, never manufactured.
- Olist's usable mass for trend analysis is **Jan 2017 → Aug 2018** (Nov 2016 has zero orders; boundary months have 0–4 orders).
- Olist is historical data (2016–2018), not live transactions.

Full evidence: [docs/source-matching-validation.md](docs/source-matching-validation.md)

---

## Repository structure

```text
olist-ecommerce-fabric-pipeline/
├── notebooks/
│   ├── 00_snapshot_generator.ipynb       # parameterised monthly as-of snapshot → PostgreSQL
│   ├── 01_bronze_olist_extract.ipynb     # incremental extraction PostgreSQL → Bronze
│   ├── 02_bronze_external_sources.ipynb  # IPCA + Nager.Date + marketing funnel → Bronze
│   ├── 03_silver_transform.ipynb         # clean, validate, integrate
│   └── 04_gold_model_build.ipynb         # star schema + Delta MERGE
├── sql/
│   ├── control_tables.sql
│   └── data_quality_checks.sql
├── local/
│   ├── upload_csvs.py                    # copy CSVs to local "blob storage" (data/blob/olist-raw/)
│   └── run_batch_load.py                 # monthly as-of loads: CSV -> local SQLite operational DB
├── docs/
│   └── source-matching-validation.md
├── architecture/
│   └── architecture.png
├── screenshots/
│   ├── lakehouse_tables.png
│   ├── pipeline_execution.png
│   └── powerbi_dashboard.png
└── README.md
```

Placeholders are added as each stage is implemented.

---

## Status / roadmap

- [x] Source selection and row-level match validation
- [x] Architecture approved (as-of snapshot simulation, external PostgreSQL, Fabric medallion)
- [ ] Provision Azure storage and PostgreSQL Flexible Server
- [ ] Build and test the snapshot generator (June–September 2017 cut-offs)
- [ ] Bronze ingestion + incremental extraction + watermark control table
- [ ] Silver transformations + data-quality checks
- [ ] Gold star-schema model with Delta MERGE
- [ ] Fabric Data Factory orchestration + run logging
- [ ] Integrate marketing funnel, IBGE IPCA, Nager.Date
- [ ] Power BI report
- [ ] Architecture diagram, screenshots and walkthrough

---

## Important modelling considerations

- Define the grain of every fact table before joining: order items are item-per-order grain; payments and reviews can be many-per-order. Facts stay separate; dimensions are shared — no fan-out, no duplicated revenue.
- The marketing funnel is its own fact linked to `DimSeller`, never inner-joined onto orders.
- IPCA and holiday flags are joined through `DimDate` (month / date grain).
- Inflation-adjusted sales are an estimate using the national IPCA index with a documented base month — not a measure of individual purchasing power.
- Never modify original source data merely to make it appear clean. Preserve raw values, identify anomalies, document exclusions.
- Gold represents the latest state; historical extracts are retained in Bronze. SCD Type 2 only where justified.

---

## Data attribution

- Olist Brazilian E-Commerce dataset — Olist (Kaggle)
- Olist Marketing Funnel dataset — Olist (Kaggle)
- IPCA — Instituto Brasileiro de Geografia e Estatística (IBGE), SIDRA
- Public holidays — Nager.Date (https://date.nager.at/)
