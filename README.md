# goodpoint

[![CI](https://github.com/datobueno/goodpoint/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/datobueno/goodpoint/actions/workflows/ci.yml)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-v0.1.0-black.svg)](CHANGELOG.md)

goodpoint is an open-source research workflow tool for turning highlighted PDFs into a navigable knowledge workspace.

The project currently provides:

- a React + Vite frontend for browsing, searching, grouping and reviewing highlights
- a FastAPI backend for PDF ingestion, highlight extraction and source-content inspection
- optional integrations for Supabase persistence and related-article discovery

## Project Status

This repository is now prepared for a first public release.

The official app surface is:

- frontend: `src/`
- backend: `backend/`

The canonical application surface is now the only supported surface in the repository.

## What The App Does

- ingest PDFs and extract color-coded highlights
- keep highlights searchable and grouped by source
- inspect full source context for a selected document
- organize highlights into clusters and spaces
- optionally fetch related academic papers from arXiv

## Quick Start

### Frontend

```bash
yarn install
yarn dev
```

Open `http://localhost:5173`.

### Backend

```bash
./start_backend.sh
```

Open `http://127.0.0.1:8000/docs`.

## Toolchain

- Node 20 via `.nvmrc`
- Python 3.11 via `.python-version`

## Environment

Copy `.env.example` to `.env` only if you need optional integrations or custom local settings.

Base local development works without external services.

Optional environment variables:

- `VITE_API_BASE`
- `ALLOWED_ORIGINS`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_KEY`
- `HUGGING_FACE`

## Repository Guide

- `src/`: official frontend application
- `backend/`: canonical backend package
- `app.py`: compatibility shim that re-exports `backend.main`
- `api_models.py`: compatibility shim that re-exports `backend.schemas.api`
- `scripts/`: utility and migration scripts
- `docs/`: public-facing project documentation

## Documentation

- [License](LICENSE)
- [Setup](docs/SETUP.md)
- [API Overview](docs/API.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Open Source Protocol](docs/OPEN_SOURCE_PROTOCOL.md)
- [Publishing Strategy](docs/PUBLISHING.md)
- [History Audit](docs/HISTORY_AUDIT.md)
- [Public Release Checklist](docs/PUBLIC_RELEASE_CHECKLIST.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)
- [Governance](GOVERNANCE.md)
- [Security](SECURITY.md)
- [Roadmap](ROADMAP.md)

## Next Hardening Steps

- shrink compatibility shims once the public backend surface is stable
- align frontend and backend API contracts
- replace residual prototype assumptions with explicit runtime adapters
- expand e2e coverage around ingestion and source-content flows

## Publishing Notes

Before the first public release, the repo should have:

- CI checks
- a cleaned public issue and PR workflow
- a release checklist and first tagged version
