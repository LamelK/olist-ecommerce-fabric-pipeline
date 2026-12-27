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

# # Fabric Notebook – Run dbt and Generate Documentation
# 
# ## Purpose
# 
# This notebook downloads the dbt project from GitHub, connects dbt to the Microsoft Fabric Warehouse, executes dbt models and tests, and generates documentation.
# 
# ## Process
# 
# ### 1. Download dbt Project
# - Downloads the latest project from the GitHub `dev` branch.
# - Extracts the project into `/tmp`.
# - Identifies the project directory.
# 
# ### 2. Configure Fabric Connection
# - Creates a `profiles.yml` configuration file.
# - Configures dbt to connect to the `olist_warehouse` Fabric Warehouse.
# - Uses Fabric Notebook authentication.
# - Sets the default schema to `silver` and configures one execution thread.
# 
# ### 3. Execute dbt Build
# - Initialises the dbt runner.
# - Executes `dbt build` to build models and run associated tests.
# - Displays the execution status of each resource.
# - Reports the overall success or failure.
# 
# ### 4. Generate dbt Documentation
# - Executes `dbt docs generate`.
# - Generates documentation files containing model information and project metadata.
# 
# ### 5. Export Documentation
# - Compresses the generated documentation files into a ZIP archive.
# - Copies the archive into the Lakehouse Files directory.
# 
# **Output:**
# `Files/dbt_docs.zip`
# 
# ## Overall Workflow
# 
# GitHub (`dev` branch) → Download dbt project → Configure Fabric connection → Run dbt build → Generate documentation → Export documentation to Lakehouse.


# CELL ********************

# =============================================================================
# CONFIGURATION
# =============================================================================

# Import libraries required to download, extract and locate the dbt project.
import requests, zipfile, io, glob

# Download and extract the dbt project from the GitHub dev branch.
url = "https://github.com/LamelK/olist-ecommerce-fabric-pipeline/archive/refs/heads/dev.zip"
z = zipfile.ZipFile(io.BytesIO(requests.get(url).content))
z.extractall("/tmp")

# Locate the extracted dbt project directory.
project_dir = glob.glob("/tmp/olist-ecommerce-fabric-pipeline-*")[0]

# Configure the dbt connection to the Fabric Warehouse.
#
# The profile defines:
#     server         - Fabric Warehouse SQL endpoint.
#     database       - Target Warehouse.
#     schema         - Default schema for dbt models.
#     authentication - Fabric Notebook authentication.
#     threads        - Number of concurrent dbt execution threads.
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

# Save the dbt connection profile for dbt to use.
open("/tmp/profiles.yml", "w").write(profiles)

# Display the dbt project location.
print("project at:", project_dir)


# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# =============================================================================
# FUNCTION 1: EXECUTE DBT BUILD
# =============================================================================

# Import the dbt runner.
from dbt.cli.main import dbtRunner

# Initialise dbt.
dbt = dbtRunner()

# Execute dbt build.
#
# This command:
#     - Builds the selected dbt models.
#     - Runs associated tests.
#     - Executes other resources included in the build selection.
res = dbt.invoke([
    "build",
    "--project-dir", project_dir,
    "--profiles-dir", "/tmp"
])

# Display the execution status of each resource.
for r in res.result or []:
    print(r.node.name, r.status)

# Display the overall execution result.
print("success:", res.success)
print("exception:", res.exception)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# =============================================================================
# FUNCTION 2: GENERATE DBT DOCUMENTATION
# =============================================================================

# Import the dbt runner.
from dbt.cli.main import dbtRunner

# Initialise dbt.
dbt = dbtRunner()

# Generate dbt documentation.
#
# This creates documentation files containing model information,
# column metadata and project details.
res = dbt.invoke([
    "docs", "generate",
    "--project-dir", project_dir,
    "--profiles-dir", "/tmp",
])

# Display the documentation generation result.
print("Success:", res.success)
print("Exception:", res.exception)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

# =============================================================================
# FUNCTION 3: EXPORT DBT DOCUMENTATION
# =============================================================================

# Import libraries required to manage and compress files.
import os
import shutil

# Locate the generated dbt documentation files.
target_dir = os.path.join(project_dir, "target")
zip_base = "/tmp/dbt_docs"
zip_file = zip_base + ".zip"

# Remove an existing ZIP archive before creating a new one.
if os.path.exists(zip_file):
    os.remove(zip_file)

# Compress the generated documentation files into a ZIP archive.
shutil.make_archive(zip_base, "zip", target_dir)

# Copy the documentation archive into the Lakehouse Files directory.
dest = "/lakehouse/default/Files/dbt_docs.zip"
shutil.copy(zip_file, dest)

# Display the saved documentation location.
print("Saved:", dest)

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
