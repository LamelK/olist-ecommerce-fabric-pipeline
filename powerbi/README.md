# Power BI report (PBIP)

This folder is a Power BI Project (PBIP) that builds the MVP Olist sales report from the Gold tables in the Fabric Warehouse.

## How to open

1. Open `OlistSales.pbip` in Power BI Desktop.
2. When prompted, sign in with the Fabric user account that can access `olist_warehouse`.
3. If Power BI asks for data source credentials, choose **Organizational account** and sign in.
4. Use **File -> Save As** to save a `.pbix`, or **Publish** to the Fabric workspace `olist-ecommerce-fabric`.

The semantic model connects to the Warehouse SQL endpoint in DirectQuery mode:

```text
server   = 3f4xu3t2w2hurcsv2ey2rm6sxq-yv6fth6rig3uphbxalcfhl33bm.datawarehouse.fabric.microsoft.com
database = olist_warehouse
schema   = gold
```

## What is included

- Six Gold tables: `fact_orders`, `fact_order_items`, `dim_date`, `dim_customers`, `dim_products`, `dim_sellers`.
- Five active one-to-many relationships.
- DAX measures: `Total Revenue`, `Total Orders`, `Avg Order Value`, `Avg Delivery Days`, `Total Item Value`.
- One report page, `Sales Overview`, with four cards, a monthly revenue line chart, orders by status, and item value by product category.

## Notes

- IPCA is not included because only June and September 2017 are loaded.
- Public holidays are not included yet.
- Gold values used in the report reflect the last dbt run.
