"""
Azure Function - monthly ops engine load.

The timer runs at 00:00 on the 1st of every month (UTC). It calls the same
run_batch_load(None) as the command line: reads the CSVs from Azure Blob
container "olist-raw" and writes the next month after the last successful
cutoff to Azure PostgreSQL.

Settings (PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD,
AZURE_STORAGE_CONNECTION_STRING) come from the Function App application
settings (environment variables).
"""

import azure.functions as func

from run_batch_load import run_batch_load

app = func.FunctionApp()


@app.timer_trigger(schedule="0 0 0 1 * *", arg_name="timer", run_on_startup=False)
def monthly_ops_load(timer: func.TimerRequest) -> None:
    """Load the next month after the last successful cutoff."""
    print("Monthly ops load started")
    run_batch_load(None)
    print("Monthly ops load finished")
