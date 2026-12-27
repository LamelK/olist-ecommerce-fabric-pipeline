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

# MARKDOWN ********************

# # IPCA – Monthly Data Extraction
# 
# ## Purpose
# 
# This notebook section retrieves monthly IPCA inflation data from the IBGE API and stores the response in the Bronze Lakehouse.
# 
# ## Process
# 
# ### 1. Determine Reporting Month
# - Uses the current `cutoff` date.
# - Extracts the year and month to construct the API reporting period.
# - Example: `2017-06-30` becomes `201706`.
# 
# ### 2. Retrieve IPCA Data
# - Sends a request to the IBGE API.
# - Retrieves the IPCA aggregate using variable `2266`.
# - Requests data at the national level (Brazil).
# 
# ### 3. Store Raw API Response
# - Saves the API response as a JSON file.
# - Stores the file in the corresponding monthly Bronze folder.
# 
# **Output example:**
# 
# `Files/bronze/load_date=2017-06-30/ipca.json`
# 
# ### 4. Verify Storage
# - Lists the contents of the monthly Bronze folder to confirm the file is present.
# 
# ## Overall Workflow
# 
# Cutoff date → Extract year/month → Request IPCA from IBGE API → Save JSON to Bronze → Verify stored file.

# PARAMETERS CELL ********************

cutoff = "2017-06-30"  # parameter cell

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# =============================================================================
# IPCA INGESTION: EXTRACT MONTHLY DATA
# =============================================================================

# Import the library required to call the IBGE API.
import requests

# Extract the year and month from the current cutoff date.
# Example: 2017-06-30 becomes 201706.
ym = cutoff[:4] + cutoff[5:7]

# Define the IBGE API endpoint.
#
# The request retrieves:
#     1737  - IPCA aggregate.
#     ym    - Requested month.
#     2266  - IPCA variable.
#     N1    - Brazil (national level).
url = (
    "https://servicodados.ibge.gov.br/api/v3/agregados/1737/"
    f"periodos/{ym}-{ym}/variaveis/2266?localidades=N1[all]"
)

# Send the request to the IBGE API.
response = requests.get(url)

# Save the API response as a JSON file in the monthly Bronze folder.
notebookutils.fs.put(f"Files/bronze/load_date={cutoff}/ipca.json", response.text, True)

# Display the contents of the monthly Bronze folder.
print(notebookutils.fs.ls(f"Files/bronze/load_date={cutoff}"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
