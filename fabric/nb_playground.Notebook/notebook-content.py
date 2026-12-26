# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "119ebdc1-e02a-49e5-bdf3-ce47279b8972",
# META       "default_lakehouse_name": "olist_lakehouse",
# META       "default_lakehouse_workspace_id": "9f597cc5-41d1-47b7-9c37-02c453af7b0b",
# META       "known_lakehouses": [
# META         {
# META           "id": "119ebdc1-e02a-49e5-bdf3-ce47279b8972"
# META         }
# META       ]
# META     },
# META     "warehouse": {
# META       "known_warehouses": []
# META     }
# META   }
# META }

# CELL ********************

spark.sql("TRUNCATE TABLE control.bronze_batches")

for t in [
    "orders", "order_items", "order_payments", "order_reviews",
    "customers", "sellers", "products", "category_translations", "ipca"
]:
    spark.sql(f"DROP TABLE IF EXISTS bronze.{t}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

spark.sql("SELECT * FROM control.bronze_batches").show()
spark.sql("SHOW TABLES IN bronze").show()

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

dbutils.fs.rm("Files/bronze", recurse=True)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
