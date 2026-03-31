# Setup

## Supported Local Mode

The supported baseline for contributors is:

- React frontend
- FastAPI backend
- local filesystem storage
- no required third-party SaaS

Optional integrations can be enabled later through environment variables.

## Recommended Versions

- Node 20 from `.nvmrc`
- Python 3.11 from `.python-version`

## Frontend

```bash
yarn install
yarn dev
```

The frontend runs on `http://localhost:5173`.

## Backend

```bash
./start_backend.sh
```

The backend runs on `http://127.0.0.1:8000`.

Swagger docs are available at `/docs`.

## Validation

```bash
yarn typecheck
yarn build
bash scripts/run_backend_tests.sh
```

## Environment Variables

Create a local `.env` only if you need custom settings.

### Base

- `VITE_API_BASE`: frontend target for the FastAPI backend
- `ALLOWED_ORIGINS`: comma-separated list of allowed browser origins

### Optional

- `SUPABASE_URL`
- `SUPABASE_SERVICE_KEY`
- `HUGGING_FACE`

If optional variables are missing, the app should still boot in local mode and optional features should fail gracefully instead of crashing at import time.

## Generated Runtime Data

These directories are runtime data, not source code:

- `generated/`
- `temp_pdfs/`

Do not commit generated outputs or user PDFs.
