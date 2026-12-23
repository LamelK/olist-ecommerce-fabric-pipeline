"""
Olist operations engine - monthly batch load (Azure Blob -> Azure PostgreSQL).

Loads the external operational database month by month. For each cutoff date
it works out what the marketplace looked like on that day, using the real
Olist timestamps, and writes only the differences.

Where the data comes from / goes to:
    - Source CSVs: Azure Blob container "olist-raw" when
      AZURE_STORAGE_CONNECTION_STRING is set; otherwise the local
      data/blob/olist-raw folder (offline runs).
    - Target database: Azure PostgreSQL when the PG* settings are set;
      otherwise the local SQLite file data/local_operational.db.
    - Settings come from the .env file in the project root first, then
      from environment variables.

Usage (run from the project root):
    python olist_operations/upload_csvs.py                          # copy CSVs to the local blob folder
    python olist_operations/run_batch_load.py --cutoff 2017-06-30   # first load (~6 months)
    python olist_operations/run_batch_load.py                       # next monthly batch
    python olist_operations/run_batch_load.py --cutoff 2017-08-31   # or pick the cutoff yourself

Run it from the project root on your PC, one cutoff at a time.

How the "as of" state is built (keys do the matching, dates only filter):
    - An order exists if it was purchased on or before the cutoff.
    - Its status follows the milestones reached by the cutoff:
      delivered > shipped > approved > created.
    - updated_at is the latest real milestone timestamp reached by the cutoff.
    - Order items and payments become visible together with their order,
      because the Olist export has no timestamp of its own for them.
    - A review appears on its creation date, once its order is visible;
      the answer appears when it has been written on or before the cutoff.
    - Customers, sellers and products appear when they are first seen in a
      visible order (the Olist files have no registration dates).
    - final_status keeps the original Olist order_status. Olist has no
      timestamp for "canceled" or "unavailable", so the moment a cancellation
      happened cannot be rebuilt; status follows the milestones above.

Known trade-off (simulation vs a real operational database):
    A real operational database changes the moment something happens. Olist
    is a static historical export, so this engine cannot receive live events.
    Nothing changes between runs, and a change only shows up from the cutoff
    month in which its timestamp falls. That is also how the Fabric pipeline
    will read the source later: one incremental extract per monthly cutoff
    (updated_at > previous cutoff AND updated_at <= cutoff), not real-time CDC.

Not loaded here:
    olist_geolocation_dataset.csv is copied to blob by upload_csvs.py but is
    not mapped into the local operational database: it has no order timestamp
    and is lookup data for the Bronze/Silver stages.
"""

import argparse
import calendar
import csv
import io
import os
import sqlite3
import ssl
from datetime import date, datetime, time, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BLOB_FOLDER = PROJECT_ROOT / "data" / "blob" / "olist-raw"
BLOB_CONTAINER = "olist-raw"
DB_FILE = PROJECT_ROOT / "data" / "local_operational.db"
ENV_FILE = PROJECT_ROOT / ".env"

ORDERS_FILE = "olist_orders_dataset.csv"
ITEMS_FILE = "olist_order_items_dataset.csv"
PAYMENTS_FILE = "olist_order_payments_dataset.csv"
REVIEWS_FILE = "olist_order_reviews_dataset.csv"
CUSTOMERS_FILE = "olist_customers_dataset.csv"
SELLERS_FILE = "olist_sellers_dataset.csv"
PRODUCTS_FILE = "olist_products_dataset.csv"
TRANSLATIONS_FILE = "product_category_name_translation.csv"

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    customer_unique_id TEXT NOT NULL,
    zip_code_prefix TEXT,
    city TEXT,
    state TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sellers (
    seller_id TEXT PRIMARY KEY,
    zip_code_prefix TEXT,
    city TEXT,
    state TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    product_id TEXT PRIMARY KEY,
    category_name TEXT,
    category_name_english TEXT,
    name_length INTEGER,
    description_length INTEGER,
    photos_qty INTEGER,
    weight_g INTEGER,
    length_cm INTEGER,
    height_cm INTEGER,
    width_cm INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS category_translations (
    category_name TEXT PRIMARY KEY,
    category_name_english TEXT
);

-- orders.status is rebuilt from the milestones; final_status is the original
-- Olist value (delivered / shipped / canceled / unavailable / ...)
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    final_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    approved_at TEXT,
    shipped_at TEXT,
    delivered_at TEXT,
    estimated_delivery_at TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
    order_id TEXT NOT NULL,
    order_item_id INTEGER NOT NULL,
    product_id TEXT NOT NULL,
    seller_id TEXT NOT NULL,
    shipping_limit_at TEXT,
    price REAL,
    freight_value REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

CREATE TABLE IF NOT EXISTS order_payments (
    order_id TEXT NOT NULL,
    payment_sequential INTEGER NOT NULL,
    payment_type TEXT,
    payment_installments INTEGER,
    payment_value REAL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (order_id, payment_sequential)
);

CREATE TABLE IF NOT EXISTS order_reviews (
    review_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    review_score INTEGER,
    comment_title TEXT,
    comment_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    answered_at TEXT,
    PRIMARY KEY (review_id, order_id)
);

-- One row per run of this script: the audit trail of the monthly loads.
CREATE TABLE IF NOT EXISTS load_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    cutoff_date TEXT NOT NULL,
    load_type TEXT NOT NULL,
    run_status TEXT NOT NULL,
    orders_inserted INTEGER NOT NULL DEFAULT 0,
    orders_updated INTEGER NOT NULL DEFAULT 0,
    order_items_inserted INTEGER NOT NULL DEFAULT 0,
    payments_inserted INTEGER NOT NULL DEFAULT 0,
    reviews_inserted INTEGER NOT NULL DEFAULT 0,
    reviews_updated INTEGER NOT NULL DEFAULT 0,
    customers_inserted INTEGER NOT NULL DEFAULT 0,
    sellers_inserted INTEGER NOT NULL DEFAULT 0,
    products_inserted INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
"""

ORDER_COLUMNS = [
    "order_id", "customer_id", "status", "final_status", "created_at",
    "updated_at", "approved_at", "shipped_at", "delivered_at", "estimated_delivery_at",
]
ORDER_CHANGED_COLUMNS = ["status", "updated_at", "approved_at", "shipped_at", "delivered_at"]

REVIEW_COLUMNS = [
    "review_id", "order_id", "review_score", "comment_title",
    "comment_message", "created_at", "updated_at", "answered_at",
]
REVIEW_CHANGED_COLUMNS = [
    "review_score", "comment_title", "comment_message", "updated_at", "answered_at",
]

ITEM_COLUMNS = [
    "order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_at",
    "price", "freight_value", "created_at", "updated_at",
]
PAYMENT_COLUMNS = [
    "order_id", "payment_sequential", "payment_type", "payment_installments",
    "payment_value", "created_at", "updated_at",
]
CUSTOMER_COLUMNS = [
    "customer_id", "customer_unique_id", "zip_code_prefix", "city", "state",
    "created_at", "updated_at",
]
SELLER_COLUMNS = ["seller_id", "zip_code_prefix", "city", "state", "created_at", "updated_at"]
PRODUCT_COLUMNS = [
    "product_id", "category_name", "category_name_english", "name_length",
    "description_length", "photos_qty", "weight_g", "length_cm", "height_cm",
    "width_cm", "created_at", "updated_at",
]
TRANSLATION_COLUMNS = ["category_name", "category_name_english"]


def parse_time(text):
    """Turn '2017-05-16 15:05:28' into a datetime. Empty values become None."""
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S")


def format_time(value):
    """Turn a datetime into text in the same format SQLite stores and can sort."""
    if value is None:
        return None
    return value.strftime("%Y-%m-%d %H:%M:%S")


def to_int(value):
    """CSV numbers arrive as text. Empty values stay empty (NULL)."""
    if value is None or value == "":
        return None
    return int(value)


def to_float(value):
    """Same as to_int, for decimal numbers."""
    if value is None or value == "":
        return None
    return float(value)


def seen_by(event_time, cutoff_end):
    """Keep an event time only if it had happened before the cutoff."""
    if event_time is None or event_time >= cutoff_end:
        return None
    return event_time


def read_csv_from_blob(file_name):
    """Read one CSV file into a list of dictionaries.
    Downloads it from Azure Blob container "olist-raw" when
    AZURE_STORAGE_CONNECTION_STRING is set; otherwise reads the local
    data/blob/olist-raw folder (offline runs)."""
    connection_string = get_setting("AZURE_STORAGE_CONNECTION_STRING")
    if connection_string:
        from azure.storage.blob import BlobServiceClient

        container = BlobServiceClient.from_connection_string(
            connection_string
        ).get_container_client(BLOB_CONTAINER)
        try:
            data = container.get_blob_client(file_name).download_blob().readall()
        except Exception as error:
            raise SystemExit(
                f"Could not read {file_name} from Azure Blob container "
                f"{BLOB_CONTAINER}: {error}"
            )
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))

    path = BLOB_FOLDER / file_name
    if not path.exists():
        raise SystemExit(f"{path} not found. Run upload_csvs.py first.")
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def build_orders_as_of(cutoff_end, raw_orders):
    """Return every order that existed on the cutoff date, with the status and
    dates the operational database would show on that day."""
    orders = []
    for row in raw_orders:
        purchased_at = parse_time(row["order_purchase_timestamp"])
        if purchased_at is None or purchased_at >= cutoff_end:
            continue  # the order had not been placed yet

        approved_at = seen_by(parse_time(row["order_approved_at"]), cutoff_end)
        shipped_at = seen_by(parse_time(row["order_delivered_carrier_date"]), cutoff_end)
        delivered_at = seen_by(parse_time(row["order_delivered_customer_date"]), cutoff_end)

        # Status follows the milestone order: delivered > shipped > approved > created.
        if delivered_at:
            status = "delivered"
        elif shipped_at:
            status = "shipped"
        elif approved_at:
            status = "approved"
        else:
            status = "created"

        # The row was last changed by the latest milestone reached so far.
        milestones = [m for m in (purchased_at, approved_at, shipped_at, delivered_at) if m]
        updated_at = max(milestones)

        orders.append({
            "order_id": row["order_id"],
            "customer_id": row["customer_id"],
            "status": status,
            "final_status": row["order_status"],
            "created_at": format_time(purchased_at),
            "updated_at": format_time(updated_at),
            "approved_at": format_time(approved_at),
            "shipped_at": format_time(shipped_at),
            "delivered_at": format_time(delivered_at),
            "estimated_delivery_at": row["order_estimated_delivery_date"] or None,
        })
    return orders


def build_items_as_of(orders_as_of, raw_items):
    """Order items become visible together with their order.
    They never change afterwards."""
    order_created = {order["order_id"]: order["created_at"] for order in orders_as_of}
    items = []
    for row in raw_items:
        created_at = order_created.get(row["order_id"])
        if created_at is None:
            continue  # the order does not exist at this cutoff
        items.append({
            "order_id": row["order_id"],
            "order_item_id": to_int(row["order_item_id"]),
            "product_id": row["product_id"],
            "seller_id": row["seller_id"],
            "shipping_limit_at": row["shipping_limit_date"] or None,
            "price": to_float(row["price"]),
            "freight_value": to_float(row["freight_value"]),
            "created_at": created_at,
            "updated_at": created_at,
        })
    return items


def build_payments_as_of(orders_as_of, raw_payments):
    """Payments become visible together with their order.
    They never change afterwards."""
    order_created = {order["order_id"]: order["created_at"] for order in orders_as_of}
    payments = []
    for row in raw_payments:
        created_at = order_created.get(row["order_id"])
        if created_at is None:
            continue
        payments.append({
            "order_id": row["order_id"],
            "payment_sequential": to_int(row["payment_sequential"]),
            "payment_type": row["payment_type"] or None,
            "payment_installments": to_int(row["payment_installments"]),
            "payment_value": to_float(row["payment_value"]),
            "created_at": created_at,
            "updated_at": created_at,
        })
    return payments


def build_reviews_as_of(cutoff_end, orders_as_of, raw_reviews):
    """A review appears when it is written, as long as its order is visible.
    The answer appears once it has been written, on or before the cutoff."""
    visible_orders = {order["order_id"] for order in orders_as_of}
    reviews = []
    seen_keys = set()
    for row in raw_reviews:
        if row["order_id"] not in visible_orders:
            continue  # the order is not in the database yet
        created_at = parse_time(row["review_creation_date"])
        if created_at is None or created_at >= cutoff_end:
            continue

        key = (row["review_id"], row["order_id"])
        if key in seen_keys:
            continue  # same review listed twice
        seen_keys.add(key)

        answered_at = seen_by(parse_time(row["review_answer_timestamp"]), cutoff_end)
        reviews.append({
            "review_id": row["review_id"],
            "order_id": row["order_id"],
            "review_score": to_int(row["review_score"]),
            "comment_title": row["review_comment_title"] or None,
            "comment_message": row["review_comment_message"] or None,
            "created_at": format_time(created_at),
            "updated_at": format_time(answered_at or created_at),
            "answered_at": format_time(answered_at),
        })
    return reviews


def build_customers_as_of(orders_as_of, raw_customers):
    """A customer appears when their first order appears
    (the Olist files have no registration date)."""
    first_order_time = {}
    for order in orders_as_of:
        customer_id = order["customer_id"]
        known = first_order_time.get(customer_id)
        if known is None or order["created_at"] < known:
            first_order_time[customer_id] = order["created_at"]

    customers = []
    for row in raw_customers:
        seen_at = first_order_time.get(row["customer_id"])
        if seen_at is None:
            continue
        customers.append({
            "customer_id": row["customer_id"],
            "customer_unique_id": row["customer_unique_id"],
            "zip_code_prefix": row["customer_zip_code_prefix"] or None,
            "city": row["customer_city"] or None,
            "state": row["customer_state"] or None,
            "created_at": seen_at,
            "updated_at": seen_at,
        })
    return customers


def build_sellers_as_of(items_as_of, raw_sellers):
    """A seller appears when their first order item appears
    (the Olist files have no registration date)."""
    first_sale_time = {}
    for item in items_as_of:
        seller_id = item["seller_id"]
        known = first_sale_time.get(seller_id)
        if known is None or item["created_at"] < known:
            first_sale_time[seller_id] = item["created_at"]

    sellers = []
    for row in raw_sellers:
        seen_at = first_sale_time.get(row["seller_id"])
        if seen_at is None:
            continue
        sellers.append({
            "seller_id": row["seller_id"],
            "zip_code_prefix": row["seller_zip_code_prefix"] or None,
            "city": row["seller_city"] or None,
            "state": row["seller_state"] or None,
            "created_at": seen_at,
            "updated_at": seen_at,
        })
    return sellers


def build_products_as_of(items_as_of, raw_products, raw_translations):
    """A product appears when its first order item appears
    (the Olist files have no registration date)."""
    first_sale_time = {}
    for item in items_as_of:
        product_id = item["product_id"]
        known = first_sale_time.get(product_id)
        if known is None or item["created_at"] < known:
            first_sale_time[product_id] = item["created_at"]

    english_names = {
        row["product_category_name"]: row["product_category_name_english"]
        for row in raw_translations
    }

    products = []
    for row in raw_products:
        seen_at = first_sale_time.get(row["product_id"])
        if seen_at is None:
            continue
        category_name = row["product_category_name"] or None
        products.append({
            "product_id": row["product_id"],
            "category_name": category_name,
            "category_name_english": english_names.get(category_name),
            # the "lenght" spelling comes from the original Olist file
            "name_length": to_int(row["product_name_lenght"]),
            "description_length": to_int(row["product_description_lenght"]),
            "photos_qty": to_int(row["product_photos_qty"]),
            "weight_g": to_int(row["product_weight_g"]),
            "length_cm": to_int(row["product_length_cm"]),
            "height_cm": to_int(row["product_height_cm"]),
            "width_cm": to_int(row["product_width_cm"]),
            "created_at": seen_at,
            "updated_at": seen_at,
        })
    return products


def build_translations(raw_translations):
    """Category translations are reference data: load them once, they never change."""
    return [
        {
            "category_name": row["product_category_name"],
            "category_name_english": row["product_category_name_english"],
        }
        for row in raw_translations
    ]


def read_settings_file():
    """Read the .env file in the project root (one KEY=VALUE per line).
    Returns an empty dictionary when the file is missing."""
    if not ENV_FILE.exists():
        return {}
    settings = {}
    for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        settings[key.strip()] = value.strip()
    return settings


def get_setting(name):
    """Return one setting: the .env file in the project root first,
    then an environment variable. None when it is not set anywhere."""
    value = read_settings_file().get(name)
    if value:
        return value
    return os.environ.get(name)


def read_db_settings():
    """Return the PostgreSQL settings, or {} when they are not set
    (then the script uses the local SQLite database)."""
    if not get_setting("PGHOST"):
        return {}
    return {
        "PGHOST": get_setting("PGHOST"),
        "PGPORT": get_setting("PGPORT") or "5432",
        "PGDATABASE": get_setting("PGDATABASE"),
        "PGUSER": get_setting("PGUSER"),
        "PGPASSWORD": get_setting("PGPASSWORD"),
    }


class PostgresConnection:
    """Makes a pg8000 connection look like the sqlite3 connection used locally:
    same ? placeholders, plus execute / executemany / executescript / commit /
    rollback / close."""

    def __init__(self, pg_connection):
        self._connection = pg_connection
        self._cursor = pg_connection.cursor()

    def execute(self, sql, params=None):
        self._cursor.execute(sql.replace("?", "%s"), params if params is not None else ())
        return self._cursor

    def executemany(self, sql, rows):
        """Run the same statement for many rows.
        INSERTs are sent in batches as one multi-row INSERT, because one
        round trip per row over the internet is very slow. Other statements
        (the order updates) are simply run one row at a time."""
        rows = list(rows)
        if not rows:
            return
        if sql.lstrip().upper().startswith("INSERT"):
            self._insert_many(sql, rows)
        else:
            for row in rows:
                self.execute(sql, row)

    def _insert_many(self, sql, rows, batch_size=500):
        """Build one INSERT with many value groups per batch, e.g.
        INSERT INTO t (a, b) VALUES (%s, %s), (%s, %s), ... ON CONFLICT DO NOTHING"""
        head, _, tail = sql.partition("VALUES")
        close = tail.index(")")
        row_template = tail[:close + 1].strip()  # e.g. "(?, ?, ?)"
        after = tail[close + 1:]                 # e.g. " ON CONFLICT DO NOTHING"
        for start in range(0, len(rows), batch_size):
            batch = rows[start:start + batch_size]
            values = ", ".join([row_template] * len(batch))
            batch_sql = f"{head.strip()} VALUES {values}{after}"
            params = [value for row in batch for value in row]
            self.execute(batch_sql, params)

    def executescript(self, sql):
        self._cursor.execute(sql)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._cursor.close()
        self._connection.close()


def connect_db():
    """Open the operational database.
    Uses Azure PostgreSQL when the PG* settings exist, otherwise the local SQLite file."""
    settings = read_db_settings()
    if settings:
        import pg8000.dbapi

        pg_connection = pg8000.dbapi.connect(
            host=settings["PGHOST"],
            port=int(settings["PGPORT"]),
            database=settings["PGDATABASE"],
            user=settings["PGUSER"],
            password=settings["PGPASSWORD"],
            ssl_context=ssl.create_default_context(),
        )
        # Our tables live in the "olist" schema. Set it per connection so
        # it does not depend on the server's default search_path.
        pg_connection.cursor().execute("SET search_path TO olist, public")
        print(f"Connected to PostgreSQL: {settings['PGHOST']} / {settings['PGDATABASE']}")
        return PostgresConnection(pg_connection)

    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    return connection


def create_tables(connection):
    """Create all tables if they do not exist yet."""
    schema = SCHEMA
    if isinstance(connection, PostgresConnection):
        # SQLite's AUTOINCREMENT keyword does not exist in PostgreSQL.
        schema = schema.replace(
            "INTEGER PRIMARY KEY AUTOINCREMENT",
            "INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY",
        )
    connection.executescript(schema)
    connection.commit()


def load_existing_rows(connection, table_name, key_columns):
    """Read a table into a dictionary keyed by its primary key, so the new
    state can be compared with what is already stored."""
    cursor = connection.execute(f"SELECT * FROM {table_name}")
    column_names = [column[0] for column in cursor.description]
    rows = {}
    for values in cursor.fetchall():
        row = dict(zip(column_names, values))
        key = tuple(row[column] for column in key_columns)
        rows[key] = row
    return rows


def insert_rows(connection, table_name, columns, rows):
    """Insert rows that are already known to be new."""
    if not rows:
        return
    placeholders = ", ".join(["?"] * len(columns))
    sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
    connection.executemany(sql, [tuple(row[column] for column in columns) for row in rows])


def update_rows(connection, table_name, columns, key_columns, rows):
    """Update existing rows, found by their primary key."""
    if not rows:
        return
    value_columns = [column for column in columns if column not in key_columns]
    assignments = ", ".join(f"{column} = ?" for column in value_columns)
    key_filter = " AND ".join(f"{column} = ?" for column in key_columns)
    sql = f"UPDATE {table_name} SET {assignments} WHERE {key_filter}"
    values = [
        tuple(row[column] for column in value_columns)
        + tuple(row[column] for column in key_columns)
        for row in rows
    ]
    connection.executemany(sql, values)


def count_rows(connection, table_name):
    """Return how many rows the table has right now."""
    return connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]


def add_new_rows(connection, table_name, columns, rows):
    """Insert rows that are not in the table yet, skip the ones already there.
    Used for tables that never change (items, payments, customers, sellers,
    products, translations). Returns the number of rows actually inserted."""
    if not rows:
        return 0
    rows_before = count_rows(connection, table_name)
    placeholders = ", ".join(["?"] * len(columns))
    sql = (
        f"INSERT INTO {table_name} ({', '.join(columns)}) "
        f"VALUES ({placeholders}) ON CONFLICT DO NOTHING"
    )
    connection.executemany(sql, [tuple(row[column] for column in columns) for row in rows])
    return count_rows(connection, table_name) - rows_before


def save_orders(connection, orders_as_of):
    """Insert new orders and update the existing ones whose status or milestone
    dates changed. Returns (inserted, updated)."""
    existing = load_existing_rows(connection, "orders", ["order_id"])
    new_orders = []
    changed_orders = []

    for order in orders_as_of:
        old_order = existing.get((order["order_id"],))
        if old_order is None:
            new_orders.append(order)
        elif any(old_order[column] != order[column] for column in ORDER_CHANGED_COLUMNS):
            changed_orders.append(order)

    insert_rows(connection, "orders", ORDER_COLUMNS, new_orders)
    update_rows(connection, "orders", ORDER_COLUMNS, ["order_id"], changed_orders)
    return len(new_orders), len(changed_orders)


def save_reviews(connection, reviews_as_of):
    """Insert new reviews and update the existing ones that changed
    (for example, a review that got its answer). Returns (inserted, updated)."""
    existing = load_existing_rows(connection, "order_reviews", ["review_id", "order_id"])
    new_reviews = []
    changed_reviews = []

    for review in reviews_as_of:
        old_review = existing.get((review["review_id"], review["order_id"]))
        if old_review is None:
            new_reviews.append(review)
        elif any(old_review[column] != review[column] for column in REVIEW_CHANGED_COLUMNS):
            changed_reviews.append(review)

    insert_rows(connection, "order_reviews", REVIEW_COLUMNS, new_reviews)
    update_rows(connection, "order_reviews", REVIEW_COLUMNS, ["review_id", "order_id"], changed_reviews)
    return len(new_reviews), len(changed_reviews)


def get_last_successful_cutoff(connection):
    """Return the cutoff date of the latest successful run, or None if no
    load has run yet."""
    row = connection.execute(
        "SELECT MAX(cutoff_date) AS last_cutoff FROM load_runs WHERE run_status = 'success'"
    ).fetchone()
    return row[0]


def get_next_month_end(last_cutoff):
    """Return the last day of the month after the last cutoff, e.g.
    2017-06-30 -> 2017-07-31. That is the default next monthly batch."""
    last_date = datetime.strptime(last_cutoff, "%Y-%m-%d").date()
    if last_date.month == 12:
        year, month = last_date.year + 1, 1
    else:
        year, month = last_date.year, last_date.month + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, last_day).strftime("%Y-%m-%d")


def parse_cutoff(cutoff_text):
    """Turn '2017-06-30' into the exclusive end of that day (2017-07-01 00:00).
    Anything with a timestamp before it had already happened by the cutoff."""
    try:
        cutoff_date = datetime.strptime(cutoff_text, "%Y-%m-%d").date()
    except ValueError:
        raise SystemExit("Cutoff must look like 2017-06-30 (YYYY-MM-DD).")
    return datetime.combine(cutoff_date + timedelta(days=1), time.min)


def now_text():
    """Current time in the text format used in the database."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def record_successful_run(connection, cutoff_text, load_type, counts, started_at):
    """Save the counts of a successful run in load_runs."""
    connection.execute(
        """
        INSERT INTO load_runs (
            cutoff_date, load_type, run_status,
            orders_inserted, orders_updated, order_items_inserted, payments_inserted,
            reviews_inserted, reviews_updated, customers_inserted, sellers_inserted,
            products_inserted, started_at, finished_at
        ) VALUES (?, ?, 'success', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            cutoff_text,
            load_type,
            counts["orders_inserted"],
            counts["orders_updated"],
            counts["order_items_inserted"],
            counts["payments_inserted"],
            counts["reviews_inserted"],
            counts["reviews_updated"],
            counts["customers_inserted"],
            counts["sellers_inserted"],
            counts["products_inserted"],
            started_at,
            now_text(),
        ),
    )


def record_failed_run(connection, cutoff_text, load_type, error, started_at):
    """Save a failed attempt, so the next run still starts from the last good cutoff."""
    connection.execute(
        """
        INSERT INTO load_runs (
            cutoff_date, load_type, run_status, error_message, started_at, finished_at
        ) VALUES (?, ?, 'failed', ?, ?, ?)
        """,
        (cutoff_text, load_type, str(error), started_at, now_text()),
    )
    connection.commit()


def print_summary(cutoff_text, load_type, counts, visible_orders):
    """Print in plain words what this run did."""
    title = "First load" if load_type == "first_load" else "Monthly load"
    print(f"\n{title} - cutoff {cutoff_text}")
    print(f"Orders visible at this cutoff: {visible_orders:,}")
    print(f"  orders         : {counts['orders_inserted']:,} inserted, {counts['orders_updated']:,} updated")
    print(f"  order_items    : {counts['order_items_inserted']:,} inserted")
    print(f"  order_payments : {counts['payments_inserted']:,} inserted")
    print(f"  order_reviews  : {counts['reviews_inserted']:,} inserted, {counts['reviews_updated']:,} updated")
    print(f"  customers      : {counts['customers_inserted']:,} inserted")
    print(f"  sellers        : {counts['sellers_inserted']:,} inserted")
    print(f"  products       : {counts['products_inserted']:,} inserted")


def run_batch_load(cutoff_text):
    """Load one cutoff date into the local operational database.
    The first run loads everything purchased up to the cutoff;
    every later run loads the next month of changes."""
    connection = connect_db()
    create_tables(connection)

    last_cutoff = get_last_successful_cutoff(connection)
    if cutoff_text is None:
        if last_cutoff is None:
            raise SystemExit("No previous load found. Pass the first cutoff, e.g. --cutoff 2017-06-30")
        cutoff_text = get_next_month_end(last_cutoff)

    cutoff_end = parse_cutoff(cutoff_text)

    if last_cutoff is not None and cutoff_text < last_cutoff:
        raise SystemExit(f"Cutoff {cutoff_text} is older than the last successful cutoff ({last_cutoff}).")

    load_type = "first_load" if last_cutoff is None else "monthly"
    started_at = now_text()

    # 1. Read the source files from "blob storage" (the local blob folder).
    raw_orders = read_csv_from_blob(ORDERS_FILE)
    raw_items = read_csv_from_blob(ITEMS_FILE)
    raw_payments = read_csv_from_blob(PAYMENTS_FILE)
    raw_reviews = read_csv_from_blob(REVIEWS_FILE)
    raw_customers = read_csv_from_blob(CUSTOMERS_FILE)
    raw_sellers = read_csv_from_blob(SELLERS_FILE)
    raw_products = read_csv_from_blob(PRODUCTS_FILE)
    raw_translations = read_csv_from_blob(TRANSLATIONS_FILE)

    # 2. Build the state as it would look on the cutoff date.
    orders_as_of = build_orders_as_of(cutoff_end, raw_orders)
    items_as_of = build_items_as_of(orders_as_of, raw_items)
    payments_as_of = build_payments_as_of(orders_as_of, raw_payments)
    reviews_as_of = build_reviews_as_of(cutoff_end, orders_as_of, raw_reviews)
    customers_as_of = build_customers_as_of(orders_as_of, raw_customers)
    sellers_as_of = build_sellers_as_of(items_as_of, raw_sellers)
    products_as_of = build_products_as_of(items_as_of, raw_products, raw_translations)
    translations = build_translations(raw_translations)

    # 3. Write only the differences, all in one transaction.
    try:
        orders_inserted, orders_updated = save_orders(connection, orders_as_of)
        counts = {
            "orders_inserted": orders_inserted,
            "orders_updated": orders_updated,
            "order_items_inserted": add_new_rows(connection, "order_items", ITEM_COLUMNS, items_as_of),
            "payments_inserted": add_new_rows(connection, "order_payments", PAYMENT_COLUMNS, payments_as_of),
            "customers_inserted": add_new_rows(connection, "customers", CUSTOMER_COLUMNS, customers_as_of),
            "sellers_inserted": add_new_rows(connection, "sellers", SELLER_COLUMNS, sellers_as_of),
            "products_inserted": add_new_rows(connection, "products", PRODUCT_COLUMNS, products_as_of),
        }
        add_new_rows(connection, "category_translations", TRANSLATION_COLUMNS, translations)
        reviews_inserted, reviews_updated = save_reviews(connection, reviews_as_of)
        counts["reviews_inserted"] = reviews_inserted
        counts["reviews_updated"] = reviews_updated

        record_successful_run(connection, cutoff_text, load_type, counts, started_at)
        connection.commit()
    except Exception as error:
        connection.rollback()
        record_failed_run(connection, cutoff_text, load_type, error, started_at)
        raise
    finally:
        connection.close()

    print_summary(cutoff_text, load_type, counts, len(orders_as_of))


def main():
    parser = argparse.ArgumentParser(description="Load one monthly batch into the local operational database.")
    parser.add_argument(
        "--cutoff",
        help="Cutoff date like 2017-06-30. Leave it empty to load the next month after the last successful run.",
    )
    args = parser.parse_args()
    run_batch_load(args.cutoff)


if __name__ == "__main__":
    main()
