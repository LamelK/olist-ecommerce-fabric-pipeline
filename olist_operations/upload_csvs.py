"""
Upload the Olist CSV files to "blob storage" (local MVP).

Locally, blob storage is just a folder: data/blob/olist-raw/.
Every .csv file in olist__data/ is copied into it, so run_batch_load.py reads
the source files from something that behaves the way the Azure container will.

Usage (run from the project root):
    python olist_operations/upload_csvs.py

When moving to Azure only this function changes: replace shutil.copy2 with
BlobServiceClient.from_connection_string(...).get_container_client("olist-raw")
.get_blob_client(file.name).upload_blob(file, overwrite=True).
"""

import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_FOLDER = PROJECT_ROOT / "olist__data"
BLOB_FOLDER = PROJECT_ROOT / "data" / "blob" / "olist-raw"


def upload_all_csvs():
    """Copy every CSV file from olist__data to the blob folder."""
    BLOB_FOLDER.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(SOURCE_FOLDER.glob("*.csv"))
    if not csv_files:
        print(f"No CSV files found in {SOURCE_FOLDER}")
        print("Download the Olist CSVs into olist__data first.")
        return

    for csv_file in csv_files:
        shutil.copy2(csv_file, BLOB_FOLDER / csv_file.name)
        size_mb = csv_file.stat().st_size / (1024 * 1024)
        print(f"Uploaded {csv_file.name} ({size_mb:.1f} MB)")

    print(f"\nDone: {len(csv_files)} files are now in {BLOB_FOLDER}")


if __name__ == "__main__":
    upload_all_csvs()
