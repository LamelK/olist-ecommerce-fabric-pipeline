# Working preferences - Olist e-commerce Fabric pipeline

How we agree to work on this project. Keep these rules in mind in every session.

## Repo hygiene
- Do NOT add unnecessary files or folders to the workspace. Never bloat the repo "just in case".
- Ask the user before creating any new file, directory, or dependency manifest.
- Prefer editing existing files over creating new ones.
- `.env` (project root, settings and secrets), `data/` (local DB, blob copy), CSV files and `.zip` are gitignored. Secrets never go in the repo.
- Scripts live in `olist_operations/` (renamed from `local/` via `local_ops_engine/`).

## Writing style
- Use simple, plain English. The user is learning, so explain in easy terms.
- Do not use em dashes in documents or replies.
- Keep answers short and concrete.

## Working with the user
- The user clicks through the Azure portal themselves. Do not drive their browser or apps; tell them what to click and let them report back.
- Explain one step at a time. When they say they are confused, slow down and use a simple analogy.

## Packages
- Install only what a script actually needs. Currently: `pg8000` (PostgreSQL driver), `azure-functions`, `azure-storage-blob`.
- Local SQLite mode uses only the Python standard library.

## Code style (human, simple)
- Use plain-English names for functions and variables (e.g. `build_orders_as_of`, `save_orders`, `run_batch_load`).
- Keep it MVP-simple: no over-engineering, no needless abstractions.
- Every module and function gets a short docstring; add a comment only where a bit of clarification helps.
- Documentation and comments in basic, easy-to-understand English.

## Testing
- Do not add lots of unnecessary test files. Validate by running the real scripts and checking counts.
- Expected order counts per month are in `docs/source-matching-validation.md`.
- Re-running a cutoff must write 0 rows (idempotency).
- Local SQLite and Azure PostgreSQL matched after every load (parity check).

## Current state (updated 2026-12-19)
- Operations engine: Azure Blob `olistdata/olist-raw` -> `olist_operations/run_batch_load.py` run from the PC -> Azure PostgreSQL `olist-source-db`. No Azure Function (deleted on 2026-12-20); the source is replayed by hand, one cutoff per run, settings in `.env` at the project root.
- Source database was wiped on 2026-12-20 to start again from the baseline `2017-06-30`.
- Fabric: workspace `olist-ecommerce-fabric`, lakehouse `olist_lakehouse` (trial). Pipeline `pl_olist_ingest` loads Bronze Parquet files into `Files/bronze/load_date=<date>/<table>/` (8 tables). Still to do: the control table watermark and the final update step, then Silver and Gold.
- Full details and next steps: `docs/progress-notes.md`.