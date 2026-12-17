# Olist E-Commerce Data Pipeline — Microsoft Fabric

Multi-source data engineering pipeline: Olist e-commerce + marketing funnel + IBGE IPCA + Nager.Date public holidays.

An end-to-end data engineering portfolio project that ingests a relational e-commerce dataset from a simulated operational database, enriches it with official external sources, and models it through a Bronze → Silver → Gold medallion architecture in Microsoft Fabric.

> **Status:** Design and source validation complete. Fabric implementation in progress.

---

## Overview

The central business dataset is the **Olist Brazilian E-Commerce** dataset (a historical export of a marketplace's operational database, covering Sep 2016 – Oct 2018). It is ingested from a simulated operational source system, then enriched with official inflation data and public-holiday dates so that business questions can be answered across sources.

**Business questions the platform is designed to answer:**

- How did nominal vs inflation-adjusted sales change over time?
- Do order volumes and delivery performance differ around national public holidays?
- Which marketing lead origins are associated with sellers who later sold on the marketplace?
- How do seller characteristics and marketplace activity differ across acquired seller groups?

---

## Architecture

```text
┌────────────────────────── SOURCE SYSTEMS ──────────────────────────┐
│  AWS RDS PostgreSQL (simulated "olist_operational" database)       │
│    orders · order_items · payments · reviews · sellers ·           │
│    customers · products · funnel (created_at / updated_at)         │
│                                                                    │
│  Public REST APIs                                                  │
│    IBGE IPCA       (monthly inflation index)  → monthly pull       │
│    Nager.Date      (Brazilian public holidays) → yearly pull       │
└──────────┬────────────────────────────────────────┬───────────────┘
           │ watermark incremental extraction        │ API pulls
           ▼                                         ▼
┌────────────────────── BRONZE (Lakehouse, Delta) ───────────────────┐
│  Raw copies + ingestion metadata (_ingested_at, _source, _batch)   │
└──────────────────────────────┬────────────────────────────────────┘
                               ▼
┌────────────────────── SILVER (Lakehouse, Delta) ───────────────────┐
│  Cleaned, typed, validated keys · DimDate (month + holiday flag)   │
│  Funnel ↔ sellers match · IPCA by month · data-quality assertions  │
└──────────────────────────────┬────────────────────────────────────┘
                               ▼
┌────────────────────── GOLD (Lakehouse, Delta) ─────────────────────┐
│  Star schema: FactOrders · FactOrderItems · FactPayments ·         │
│  FactReviews · FactDelivery · FactMarketingDeals ·                 │
│  DimCustomer · DimProduct · DimSeller · DimDate · DimInflation     │
└──────────────────────────────┬────────────────────────────────────┘
                               ▼
                      Power BI report on Gold
```

**Extraction patterns demonstrated:**

| Source | Pattern | Rhythm |
|---|---|---|
| Olist orders family (orders, items, payments, reviews) | Watermark-based incremental (`updated_at`) + Delta MERGE | Monthly batches |
| Olist snapshot tables (sellers, customers, products, funnel) | Full refresh | Once per run |
| IBGE IPCA | REST API, period watermark | Monthly |
| Nager.Date | REST API | Yearly (2016–2018) |
| Simulation harness | Month-by-month replay of the operational DB (inserts + lifecycle updates) | Per simulated month |

---

## Data sources

| # | Source | Type | Join key | Link |
|---|---|---|---|---|
| 1 | **Olist E-Commerce** (9 CSVs) | Relational tables | internal PK/FK (`order_id`, `product_id`, `seller_id`, `customer_id`) | https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce |
| 2 | **Olist Marketing Funnel** (2 CSVs) | Relational tables | `seller_id` → Olist sellers; `mql_id` within funnel | https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist |
| 3 | **IBGE IPCA** (SIDRA table 1737, variable 2266) | REST API | year-month → order date | https://sidra.ibge.gov.br/tabela/1737 |
| 4 | **Nager.Date** | REST API | country + calendar date | https://date.nager.at/ |

---

## Validated source matching (measured before build)

All four sources were tested for row-level matches against the Olist tables.

| Join | Result |
|---|---|
| Marketing closed deals → Olist sellers (`seller_id`) | **380 / 842 deals (45.1%)** match a seller; 462 (54.9%) match nothing. Matched sellers = 12.3% of Olist's 3,095 sellers. All 380 matched sellers signed before their first sale (100% temporal coherence) |
| Marketing MQL → closed deals (`mql_id`) | 842 / 842 (100%); 8,000 MQLs → 842 deals = 10.5% conversion |
| IBGE IPCA → order months | 25 / 25 order months covered (100%); 26 months fetched, 0 nulls |
| Nager.Date → order dates | 100% date coverage; **2,029 orders (2.04%)** fall on national public holidays (after filtering to `global = true` AND `types` contains `Public` — excludes Carnival and the São Paulo-only 9 July holiday) |
| Olist internal keys | 99,441 orders — unique `order_id`; 0 orphan order items; 3,095 sellers all have sales |

**Coverage notes / caveats:**

- The marketing-funnel match is a **partial join**: seller-acquisition analysis is scoped to the **380 matched sellers** only. The 462 unmatched closed deals are absent from every Olist table (verified: format-normalised re-check, prefix matching, raw text search, second mirror) — the two datasets simply partially overlap.
- Olist's usable mass for trend analysis is **Jan 2017 → Aug 2018** (Sep–Dec 2016 and Sep–Oct 2018 have near-zero orders; Nov 2016 has none).
- Olist is historical data (2016–2018), not live transactions.

---

## Repository structure

```text
olist-ecommerce-fabric-pipeline/
├── notebooks/
│   ├── 00_simulate_source.ipynb          # replay Olist into RDS month by month
│   ├── 01_bronze_olist_extract.ipynb     # watermark extraction RDS → Bronze
│   ├── 02_bronze_external_apis.ipynb     # IPCA + Nager.Date → Bronze
│   ├── 03_silver_transform.ipynb         # clean, validate, integrate
│   └── 04_gold_model_build.ipynb         # star schema
├── sql/
│   ├── control_tables.sql                # batch config / watermark / run log
│   └── data_quality_checks.sql           # DQ assertions
├── docs/
│   └── source-matching-validation.md     # measured join validation
├── architecture/
│   └── architecture.png
├── screenshots/
│   ├── lakehouse_tables.png
│   ├── pipeline_execution.png
│   └── powerbi_dashboard.png
└── README.md
```

> Placeholders are added as each stage is implemented.

---

## Status / roadmap

- [x] Source selection and row-level match validation
- [ ] Provision AWS RDS PostgreSQL (simulated operational DB) and seed script
- [ ] Bronze ingestion (watermark + API pulls)
- [ ] Silver transformations and data-quality assertions
- [ ] Gold star-schema model
- [ ] Fabric Data Factory pipeline orchestration
- [ ] Power BI report
- [ ] Architecture diagram and screenshots

---

## Important modelling considerations

- Define the grain of every fact table before joining: order items are item-per-order grain, payments and reviews can be many-per-order. Facts stay separate; dimensions are shared — no fan-out, no duplicated revenue.
- The marketing funnel is its own fact linked to `DimSeller`, never inner-joined onto orders.
- IPCA and holiday flags are joined through `DimDate` (month / date grain).
- Inflation-adjusted sales are an estimate using the national IPCA index with a documented base month — not a measure of individual purchasing power.
- National public holidays only: filter Nager.Date to `global = true` AND `types` contains `Public`.
- Never commit credentials or connection strings. Secrets live in Fabric connections / Key Vault; only masked or synthetic examples in documentation.

---

## Data attribution

- Olist Brazilian E-Commerce dataset — Olist (Kaggle)
- Olist Marketing Funnel dataset — Olist (Kaggle)
- IPCA — Instituto Brasileiro de Geografia e Estatística (IBGE), SIDRA
- Public holidays — Nager.Date (https://date.nager.at/)
