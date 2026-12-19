# Working preferences - Olist e-commerce Fabric pipeline

How we agree to work on this project. Keep these rules in mind in every session.

## Repo hygiene
- Do NOT add unnecessary files or folders to the workspace. Never bloat the repo "just in case".
- Ask the user before creating any new file, directory, or dependency manifest.
- Prefer editing existing files over creating new ones.
- `data/` (local DB, blob copy, `.env`), CSV files, `.zip` and `.env` are gitignored. Secrets never go in the repo.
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
- Operations engine done and live on Azure: Blob `olistdata/olist-raw` -> Azure Function `olist-operations-engine` (timer `0 0 0 1 * *`) -> Azure PostgreSQL `olist-source-db`.
- Loaded through 2017-11-30 (39,757 orders). Next: the Fabric layer (Bronze, Silver, Gold).
- Fabric: workspace `olist-ecommerce-fabric`, lakehouse `olist_lakehouse` (trial). Pipeline `pl_olist_ingest` ran green: Bronze Parquet files for cutoff 2017-11-30 under `Files/bronze/cutoff=2017-11-30/<table>/` (8 tables). Next: register Bronze as Delta tables, then Silver.
- Full details and next steps: `docs/progress-notes.md`.