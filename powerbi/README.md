# Power BI report (PBIP)

This folder is a Power BI Project (PBIP) that builds the MVP Olist sales report from the Gold tables in the Fabric Warehouse.

## How to open

Power BI Desktop stores connection credentials on the local PC. A PBIP does not contain them, so a fresh PC needs one connection first.

1. In Power BI Desktop go to **Home -> Get data -> SQL Server**.
2. Enter the Fabric Warehouse server and database below, choose **DirectQuery**, and click **OK**.
3. Choose **Organizational account**, sign in with the Microsoft 365 work account that can access the Fabric workspace, then click **Connect**.
4. Close that temporary report, then open `OlistSales.pbip` in Power BI Desktop. The model should now load using the saved Fabric credential.
5. Check the `Overview` page. If visuals are empty, click **Refresh**.
6. Use **File -> Save As** to save a `.pbix` in this folder, or **Publish** to the Fabric workspace `olist-ecommerce-fabric`.

If the model still shows `Integrated Security not supported`, open **File -> Options and settings -> Data source settings**, select the Warehouse endpoint, and use **Edit Credentials** to set the same **Organizational account**.

The semantic model connects to the Warehouse SQL endpoint in DirectQuery mode:

```text
server   = 3f4xu3t2w2hurcsv2ey2rm6sxq-yv6fth6rig3uphbxalcfhl33bm.datawarehouse.fabric.microsoft.com
database = olist_warehouse
schema   = gold
```

## What is included

- Nine Gold tables: `fact_orders`, `fact_order_items`, `fact_order_payments`, `fact_order_reviews`, `dim_date`, `dim_customers`, `dim_products`, `dim_sellers`, `dim_ipca`.
- Seven active one-to-many relationships.
- 15 DAX measures: `Total Revenue`, `Total Orders`, `Avg Order Value`, `Avg Delivery Days`, `Total Item Value`, `Unique Customers`, `Revenue per Customer`, `Customer Orders`, `Customer Revenue`, `Latest Reporting Month`, `Latest IPCA Index`, `Total Payments`, `Avg Installments`, `Total Reviews`, `Avg Review Score`.
- Money measures use the Brazilian real format (`R$ #,0.00`).
- One report page, **Overview**:
  - KPI cards: total revenue, total orders, average order value, average delivery days, unique customers, revenue per customer, and latest reporting month.
  - **Revenue Trend** line chart with labelled axes and revenue in `R$`.
  - **Top 10 Customers by Revenue** table, grouped by `customer_unique_id` (the same real person across orders), with state, orders and revenue.
  - **Revenue by State** horizontal bar chart with labelled axes, sorted highest first.
  - **Orders by Final Status** column chart with labelled axes and data labels.
  - **IPCA Index** line chart by month.
- A custom theme, `StaticResources/RegisteredResources/OlistTheme.json`, with a navy and teal palette, light page background, and white rounded cards.

## Report file layout

The report uses enhanced PBIR under `OlistSales.Report/definition`: `version.json`, `report.json`, `pages/pages.json`, one page folder, and one `visual.json` per visual. The theme is referenced from `report.json` and stored under `StaticResources/RegisteredResources/`.

## Notes

- Gold contains all historical orders loaded so far, not only the latest month. The line chart shows order months from each order's original purchase date.
- `fact_orders.status` is the simulated lifecycle state. `fact_orders.final_status` is the original Olist CSV outcome including canceled and unavailable orders. The Orders by Final Status visual should be switched to `final_status`; this is a known follow-up in the saved report. See [Order status columns](../docs/local-db-schema.md#order-status-columns).
- IPCA has only June and September 2017 loaded, so the IPCA line chart currently has two points until missing months are backfilled.
- The top customers table uses a visual-level Top N filter on customer revenue (top 10). The ranking groups customers by `customer_unique_id`.
- `Unique Customers` uses `DISTINCTCOUNT(dim_customers[customer_unique_id])` to count real people rather than order-customer records.
- Public holidays are not included yet.
- Gold values used in the report reflect the last dbt run.
