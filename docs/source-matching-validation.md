# Olist Multi-Source Project - Row-Level Matching Validation

**Validated on:** 2026-12-17
**Purpose:** Prove (with real data, not assumptions) whether the planned sources actually match at row level before building the Fabric pipeline.

---

## TL;DR

| Source | Join key | Row-level match result | Status |
|---|---|---|---|
| IBGE IPCA → Olist orders | year-month | **25 of 25 order months (100%)** have an IPCA value | ✅ Full |
| Nager.Date BR holidays → Olist orders | calendar date | **Every order date covered (100%)**; 2,029 orders (2.04%) fall on national public holidays | ✅ Full (needs filter rule) |
| Olist internal keys | `order_id`, `seller_id` | No duplicate order IDs, no orphan order items | ✅ Clean |

**Conclusion:** the 3-source plan is sound. Both external joins are complete, nothing is broken or mismatched.

---

## 1. The three sources in plain language

**Olist = a Brazilian online shopping mall.** Independent shops (sellers) sell to customers; Olist keeps records.

| # | Source | What it is, simply | Size |
|---|---|---|---|
| 1 | **Olist E-Commerce** (9 CSV files) | The mall's own records: orders, order items, payments, reviews, products, sellers, customers, geolocation, category names | ~99k orders, 3,095 sellers |
| 2 | **IBGE IPCA** (Brazil's official inflation index) | One monthly inflation number for Brazil | monthly series |
| 3 | **Nager.Date** (public holiday API) | The list of Brazilian public holiday dates per year | yearly lists |

**"Row-level match"** = take every line (row) in one source, look up its ID (or date) in the other source, and see if something comes back.

---

## 2. How it was tested

- Olist CSVs were downloaded from public GitHub mirrors of the Kaggle files (Kaggle itself requires a login):
  - `https://raw.githubusercontent.com/thuynh323/SQL-olist-e-commerce/master/csv%20data%20files/...`
  - The `olist_sellers_dataset.csv` was additionally re-downloaded from a **second independent mirror** (`mara/mara-olist-ecommerce-data`) and the seller ID sets were confirmed **identical** (rules out a corrupted download).
- IPCA was queried live from the official IBGE SIDRA API:
  - `https://servicodados.ibge.gov.br/api/v3/agregados/1737/periodos/<201609...201810>/variaveis/2266?localidades=N1[all]`
  - Table 1737, variable 2266 = "IPCA - Número-índice (base: dezembro de 1993 = 100)". Variable 63 = monthly % change is also available.
- Holidays were queried live from Nager.Date:
  - `https://date.nager.at/api/v3/PublicHolidays/{2016|2017|2018}/BR`
- All matching/validation was done with Python scripts using the standard `csv` module.

---

## 3. Results in detail

### 3.1 IBGE IPCA → Olist orders (year-month) - FULL MATCH

| Check | Result |
|---|---|
| Olist `order_purchase_timestamp` range | 2016-09-04 21:15:19 → 2018-10-17 17:30:18 |
| Distinct year-months with orders | 25 |
| Month with zero orders | **2016-11** (a real gap in the data) |
| IPCA months requested (201609-201810) and returned | 26 requested, 26 returned, **0 nulls** |
| Order months that have an IPCA value | **25 / 25 = 100%** |
| Example values (variable 2266, Dec-1993 = 100) | 2016-09 = 4740.53 → 2018-10 = 5103.69 |

**What this means for the project:** join IPCA at month grain through the date dimension (`DimDate` month attribute). Every month where orders exist has an inflation number.

---

### 3.2 Nager.Date BR holidays → Olist orders (calendar date) - FULL MATCH, NEEDS A FILTER

| Check | Result |
|---|---|
| API coverage 2016, 2017, 2018 | 14 holiday entries per year (42 distinct dates) |
| Entries that are national official holidays (`global == true` AND `types` contains `"Public"`) | 33 (11 per year) |
| Of those, Easter Sunday (always a Sunday) | 1 per year → 8 (2016), 9 (2017), 10 (2018) national holidays fall on a Mon-Sat |
| **What MUST be filtered out** | 2 Carnival days/year (types = `Bank`, `Optional`, not official public holidays) · 9 July "Constitutionalist Revolution 1932" (`global: false`, São Paulo state only) · Easter Sunday is harmless but always a Sunday |
| Orders on **filtered national public holiday dates** | **2,029 / 99,441 = 2.04%** |
| Orders on unfiltered "any holiday entry" dates (incl. Carnival + SP-only day) | 2,811 / 99,441 = 2.83%, **over-counts**, do not use |

**Filter rule:**
```sql
-- keep only true national public holidays
is_holiday = global = true AND 'Public' IN types
```

**What this means for the project:** store the raw Nager entries in Bronze, apply the filter in Silver, and expose `is_national_holiday` on `DimDate`. Without the filter, you would treat Carnival and a São Paulo state holiday as national holidays.

---

### 3.3 Olist internal key sanity

| Check | Result |
|---|---|
| `orders`: rows vs distinct `order_id` | 99,441 / 99,441, ✅ PK valid |
| `order_items`: rows | 112,650 |
| `order_items` → `orders` orphan `order_id`s | 0, ✅ FK valid |
| Orders that have no items | 775 (99,441 − 98,666 distinct orders in items), mostly cancelled/unavailable |
| `sellers`: rows vs distinct `seller_id` | 3,095 / 3,095 |
| Sellers appearing in `order_items` | 3,095 / 3,095 (all sold at least once) |
| Order status mix | delivered 96,478 · shipped 1,107 · canceled 625 · unavailable 609 · invoiced 314 · processing 301 · created 5 · approved 2 |

---

### 3.4 Olist order volumes by month - trim the boundary months

| Month | Orders | | Month | Orders |
|---|---:|---|---|---:|
| 2016-09 | 4 | | 2017-12 | 5,673 |
| 2016-10 | 324 | | 2018-01 | 7,269 |
| 2016-11 | **0** | | 2018-02 | 6,728 |
| 2016-12 | 1 | | 2018-03 | 7,211 |
| 2017-01 | 800 | | 2018-04 | 6,939 |
| 2017-02 | 1,780 | | 2018-05 | 6,873 |
| 2017-03 | 2,682 | | 2018-06 | 6,167 |
| 2017-04 | 2,404 | | 2018-07 | 6,292 |
| 2017-05 | 3,700 | | 2018-08 | 6,512 |
| 2017-06 | 3,245 | | 2018-09 | 16 |
| 2017-07 | 4,026 | | 2018-10 | 4 |
| 2017-08 | 4,331 | | | |
| 2017-09 | 4,285 | | | |
| 2017-10 | 4,631 | | | |
| 2017-11 | 7,544 | | | |

**Rule:** monthly trend analysis should use **2017-01 → 2018-08 only**. The first/last months (4, 1, 16, 4 orders) would make charts crash to zero and look like the business died; the data just had not started/ended yet.

---

## 4. What to put in the project (DQ assertions + README)

**Data-quality assertions to implement in the Silver layer / a `data_quality_checks.sql`:**

1. `orders.order_id` is unique and not null.
2. Every `order_items.order_id` exists in `orders` (0 orphans).
3. Every `order_items.seller_id` exists in `sellers` (0 orphans).
4. Every order year-month in scope (2017-01 → 2018-08) has exactly one IPCA row (expected 20/20; all 25 order months = 100%).
5. Every `DimDate` date is classified as holiday or not; national holiday count per year = 11 entries incl. Easter Sunday.
6. Order status `canceled` / `unavailable` rows treated per documented rule when computing revenue.
7. Flag that 2016-11 has zero orders and that 2016-09/10/12 and 2018-09/10 are tiny boundary months (excluded from trend analysis).

**README wording (suggested):**
- "IPCA covers 100% of order months (25/25)."
- "Nager.Date BR: 33 national public-holiday entries across 2016-2018 (11/year) after excluding Carnival (Bank/Optional) and the São Paulo-only 9 July holiday; 2,029 orders (2.04%) fall on national public holidays."
- "Olist's usable mass for trends is 2017-01 → 2018-08."

---

## 5. Caveats

- Numbers were measured from GitHub mirrors of the Kaggle CSVs (the sellers list was cross-checked against two mirrors). Re-run the checks against your own fresh Kaggle download to confirm.
- Olist is historical marketplace data covering **2016-09 to 2018-10**. It is not live data.
- All measurements are as of 2026-12-17; live APIs (IBGE SIDRA, Nager.Date) may be revised over time.
- "Match" means a shared identifier or date. It does not prove causation (e.g. holidays vs orders). That stays an analytical question, not an assumption.