# Architecture

## Overview

Highlights Clean is a two-surface application:

- a React client for review and interaction
- a FastAPI backend for PDF processing and APIs

The codebase is being tightened for public release, with the canonical frontend isolated and the backend now split into a package with routers, services and repositories.

## Frontend

The canonical frontend lives in `src/`.

Key areas:

- `src/App.tsx`: current application shell
- `src/views/`: page-level views
- `src/components/`: UI building blocks
- `src/hooks/`: API and state hooks
- `src/lib/`: helpers and API client code

## Backend

The canonical backend entrypoint is `backend/main.py`.

Key backend areas:

- `backend/main.py`: FastAPI assembly, middleware and router registration
- `backend/core/`: paths, config, logging and shared error helpers
- `backend/routers/highlights.py`: highlights CRUD and list endpoints
- `backend/routers/search.py`: search and grouping endpoints
- `backend/routers/pdf_processing.py`: PDF upload and extraction endpoints
- `backend/routers/keyterms.py`: keyterm state endpoints
- `backend/routers/collections.py`: clusters and spaces
- `backend/routers/source_content.py`: source content and export endpoints
- `backend/routers/arxiv.py`: related article lookup
- `backend/services/`: normalization, extraction, embedding, search and external adapters
- `backend/repositories/`: storage adapters
- `backend/models/`: domain models
- `backend/schemas/`: API request/response contracts

## Storage Strategy

Baseline local mode uses JSON and generated artifacts on disk.

Supabase is treated as an optional adapter, not as a requirement for local development.

## External Integrations

- Supabase: optional persistence backend
- Hugging Face / Phi-4: optional query-generation helper
- arXiv: optional related-article lookup

These integrations should never prevent the core application from booting locally.

## Next Hardening Steps

- reduce or remove compatibility shims once the public import surface is stable
- make API contracts explicit and documented
- expand smoke and e2e coverage around ingestion and source-content flows
