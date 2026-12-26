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
# META     "environment": {
# META       "environmentId": "bcbfab55-d5d1-9f82-4853-ac31391b1a84",
# META       "workspaceId": "00000000-0000-0000-0000-000000000000"
# META     }
# META   }
# META }

# MARKDOWN ********************

# # Generate and Export dbt Documentation
# 
# Downloads the latest dbt project from the GitHub `dev` branch, configures the Fabric Warehouse connection, and generates dbt documentation.
# 
# ### Process
# 1. Download and extract the dbt project from GitHub.
# 2. Configure the Fabric Warehouse connection using Notebook authentication.
# 3. Generate documentation using `dbt docs generate`.
# 4. Package the generated documentation into a ZIP archive.
# 5. Copy the ZIP archive to Lakehouse Files.
# 
# **Output:** `Files/dbt_docs.zip`

# CELL ********************


# Import required libraries
import requests, zipfile, io, glob

# Download and extract the dbt project from the GitHub dev branch
url = "https://github.com/LamelK/olist-ecommerce-fabric-pipeline/archive/refs/heads/dev.zip"
z = zipfile.ZipFile(io.BytesIO(requests.get(url).content))
z.extractall("/tmp")

# Locate the extracted dbt project directory
project_dir = glob.glob("/tmp/olist-ecommerce-fabric-pipeline-*")[0]

# Configure the dbt connection to the Fabric Warehouse
profiles = """
olist:
  target: fabric
  outputs:
    fabric:
      type: fabric
      server: 3f4xu3t2w2hurcsv2ey2rm6sxq-yv6fth6rig3uphbxalcfhl33bm.datawarehouse.fabric.microsoft.com
      database: olist_warehouse
      schema: silver
      authentication: fabricnotebook
      threads: 1
"""

# Save the dbt connection profile
open("/tmp/profiles.yml", "w").write(profiles)

# Display the dbt project location
print("project at:", project_dir)


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# Import the dbt runner
from dbt.cli.main import dbtRunner

# Initialise dbt
dbt = dbtRunner()

# Run dbt build (models, tests and other selected resources)
res = dbt.invoke([
    "build",
    "--project-dir", project_dir,
    "--profiles-dir", "/tmp"
])

# Display the execution status of each resource
for r in res.result or []:
    print(r.node.name, r.status)

# Display the overall execution result
print("success:", res.success)
print("exception:", res.exception)


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

from dbt.cli.main import dbtRunner

dbt = dbtRunner()

# Generate dbt documentation
res = dbt.invoke([
    "docs", "generate",
    "--project-dir", project_dir,
    "--profiles-dir", "/tmp",
])

print("Success:", res.success)
print("Exception:", res.exception)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import os
import shutil

# Locate dbt documentation files
target_dir = os.path.join(project_dir, "target")
zip_base = "/tmp/dbt_docs"
zip_file = zip_base + ".zip"

# Create ZIP archive
if os.path.exists(zip_file):
    os.remove(zip_file)

shutil.make_archive(zip_base, "zip", target_dir)

# Copy ZIP to Lakehouse Files
dest = "/lakehouse/default/Files/dbt_docs.zip"
shutil.copy(zip_file, dest)

print("Saved:", dest)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

path = "/lakehouse/default/Files/dbt_docs.zip"

print("Exists:", notebookutils.fs.exists(path))
print("Size:", notebookutils.fs.ls("/lakehouse/default/Files"))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
