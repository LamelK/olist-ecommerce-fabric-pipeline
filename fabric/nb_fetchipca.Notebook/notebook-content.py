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
# META     }
# META   }
# META }

# PARAMETERS CELL ********************

cutoff = "2017-06-30"  # parameter cell

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# IPCA: extract ONE month per request (the current cutoff month).
import requests

ym = cutoff[:4] + cutoff[5:7]  # "201706"

url = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/1737/"
    f"periodos/{ym}-{ym}/variaveis/2266?localidades=N1[all]"
)

response = requests.get(url)
notebookutils.fs.put(f"Files/bronze/load_date={cutoff}/ipca.json", response.text, True)

print(notebookutils.fs.ls(f"Files/bronze/load_date={cutoff}"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
