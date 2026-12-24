# Operational database - schema & ERD

The operational database is built by `olist_operations/run_batch_load.py`.
It has **9 tables**: 8 operational tables + 1 audit table (`load_runs`).

The same 9 tables (same columns and keys) are created automatically in Azure PostgreSQL
(`olist-source-db`), in the **`olist` schema** (`olist.orders`, `olist.load_runs`, ...). The script runs
`SET search_path TO olist, public` on every PostgreSQL connection, so unqualified names go to `olist`.
The default `public` schema is left empty. The script writes to PostgreSQL when the `PG*` settings exist
(in the `.env` file at the project root, which wins over environment variables), otherwise to the local
SQLite file `data/local_operational.db`.

**Keys do the matching, dates only filter.** Every link below is an ID key
(`order_id`, `customer_id`, `seller_id`, `product_id`). No table is joined to
another by date.

---

## ERD

```mermaid
erDiagram
    customers ||--o{ orders : "places"
    orders ||--o{ order_items : "contains"
    orders ||--o{ order_payments : "paid with"
    orders ||--o{ order_reviews : "reviewed in"
    sellers ||--o{ order_items : "sells"
    products ||--o{ order_items : "included in"
    category_translations |o--o{ products : "translates"

    customers {
        TEXT customer_id PK
        TEXT customer_unique_id "same person, repeating across orders"
        TEXT zip_code_prefix
        TEXT city
        TEXT state
        TEXT created_at "first order time"
        TEXT updated_at
    }

    sellers {
        TEXT seller_id PK
        TEXT zip_code_prefix
        TEXT city
        TEXT state
        TEXT created_at "first sale time"
        TEXT updated_at
    }

    products {
        TEXT product_id PK
        TEXT category_name FK "may be empty"
        TEXT category_name_english
        INTEGER name_length
        INTEGER description_length
        INTEGER photos_qty
        INTEGER weight_g
        INTEGER length_cm
        INTEGER height_cm
        INTEGER width_cm
        TEXT created_at "first sale time"
        TEXT updated_at
    }

    category_translations {
        TEXT category_name PK
        TEXT category_name_english
    }

    orders {
        TEXT order_id PK
        TEXT customer_id FK
        TEXT status "rebuilt: created/approved/shipped/delivered"
        TEXT final_status "original Olist order_status"
        TEXT created_at "purchase time"
        TEXT updated_at "latest milestone reached"
        TEXT approved_at
        TEXT shipped_at
        TEXT delivered_at
        TEXT estimated_delivery_at
    }

    order_items {
        TEXT order_id PK, FK
        INTEGER order_item_id PK
        TEXT product_id FK
        TEXT seller_id FK
        TEXT shipping_limit_at
        REAL price
        REAL freight_value
        TEXT created_at "same as its order"
        TEXT updated_at
    }

    order_payments {
        TEXT order_id PK, FK
        INTEGER payment_sequential PK
        TEXT payment_type
        INTEGER payment_installments
        REAL payment_value
        TEXT created_at "same as its order"
        TEXT updated_at
    }

    order_reviews {
        TEXT review_id PK
        TEXT order_id PK, FK
        INTEGER review_score
        TEXT comment_title
        TEXT comment_message
        TEXT created_at "review creation date"
        TEXT updated_at
        TEXT answered_at
    }

    load_runs {
        INTEGER run_id PK
        TEXT cutoff_date
        TEXT load_type "first_load / monthly"
        TEXT run_status "success / failed"
        INTEGER orders_inserted
        INTEGER orders_updated
        INTEGER order_items_inserted
        INTEGER payments_inserted
        INTEGER reviews_inserted
        INTEGER reviews_updated
        INTEGER customers_inserted
        INTEGER sellers_inserted
        INTEGER products_inserted
        TEXT error_message
        TEXT started_at
        TEXT finished_at
    }
```

`load_runs` has no links. It is the audit trail of the batch loads. The last `success` row
also holds the current as-of date of the database (`cutoff_date`).

---

## Order status columns

The Olist orders CSV has only **one** status column: `order_status`.

Our `orders` table has **two** status columns, and they mean different things:

| Column | Where it comes from | What it means | Example |
|---|---|---|---|
| `final_status` | Copied unchanged from CSV `order_status` | The real outcome Olist recorded for the order | `delivered`, `shipped`, `canceled`, `unavailable`, `invoiced`, `processing`, `created`, `approved` |
| `status` | Created by `run_batch_load.py` from milestone dates as of the cutoff | The simulated operational state at that point in time | `created`, `approved`, `shipped`, `delivered` |

The simulation builds `status` in this order:

1. `delivered_at` has been reached -> `delivered`
2. otherwise `shipped_at` has been reached -> `shipped`
3. otherwise `approved_at` has been reached -> `approved`
4. otherwise -> `created`

`status` changes when a later milestone enters the cutoff. `final_status` never changes.

Example: Olist marks an order `canceled`, but the CSV has no cancellation timestamp and the order has no approved, shipped or delivered dates. Then `final_status = 'canceled'` while the simulated `status = 'created'`. The simulation cannot know when the cancellation happened, but `final_status` preserves the original outcome.

Use `final_status` for business reporting, such as delivered versus canceled orders. Use `status` only for the simulated month-by-month lifecycle. Both columns flow unchanged from source `orders` through Silver into `gold.fact_orders`.

---

## How the tables link

| Parent | Child | Key | Meaning |
|---|---|---|---|
| `customers` | `orders` | `customer_id` | one customer row per order in Olist; one customer can place many orders |
| `orders` | `order_items` | `order_id` | the items inside an order (one row per item) |
| `orders` | `order_payments` | `order_id` | the payment(s) of an order (a payment can be split into several rows) |
| `orders` | `order_reviews` | `order_id` | the review(s) written for an order |
| `sellers` | `order_items` | `seller_id` | which shop sold that item |
| `products` | `order_items` | `product_id` | which product that item is |
| `category_translations` | `products` | `category_name` | Portuguese → English category name (optional; some products have no category) |

**Note on `customers.customer_unique_id`:** it groups the same real person across several
`customer_id`s (Olist gives a new `customer_id` per order). It is not a key to any
table, just an identifier you can group by.

---

## Table grain (important for joins)

| Table | One row = |
|---|---|
| `orders` | one order |
| `order_items` | one item line of an order (an order can have several) |
| `order_payments` | one payment line of an order (an order can have several) |
| `order_reviews` | one review (an order can have more than one) |
| `customers` | one customer record |
| `sellers` | one seller |
| `products` | one product |

Because items, payments and reviews are all many-per-order, joining them all to
`orders` in one query multiplies rows. Aggregate each first, or join them separately (see examples).

---

## Dates on each table

| Table | `created_at` | `updated_at` |
|---|---|---|
| `orders` | purchase timestamp | latest milestone reached by the cutoff |
| `order_items` / `order_payments` | its order's purchase timestamp | same as `created_at` (never changes) |
| `order_reviews` | review creation date | answer time if answered, otherwise `created_at` |
| `customers` | first order of that customer | same as `created_at` |
| `sellers` | first sale of that seller | same as `created_at` |
| `products` | first sale of that product | same as `created_at` |
| `category_translations`, `load_runs` | not time-based | not applicable |

Only `orders` and `order_reviews` have real change timestamps; everything else
is visible from the moment its first order appears.

---

## Example queries

Order with its customer, items, seller and product:

```sql
SELECT o.order_id, o.status, c.state,
       i.product_id, s.seller_id, p.category_name_english
FROM orders o
JOIN customers c  ON c.customer_id = o.customer_id
JOIN order_items i ON i.order_id = o.order_id
JOIN sellers s     ON s.seller_id = i.seller_id
JOIN products p    ON p.product_id = i.product_id;
```

Order totals (aggregate payments separately so items don't multiply them):

```sql
SELECT o.order_id,
       SUM(i.price + i.freight_value) AS items_and_freight,
       (SELECT SUM(p.payment_value) FROM order_payments p WHERE p.order_id = o.order_id) AS paid
FROM orders o
JOIN order_items i ON i.order_id = o.order_id
GROUP BY o.order_id;
```

What each batch load did:

```sql
SELECT cutoff_date, load_type, run_status,
       orders_inserted, orders_updated
FROM load_runs
ORDER BY run_id;
```
