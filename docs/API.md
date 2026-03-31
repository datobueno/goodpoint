# API Overview

This document summarizes the current HTTP API surface used by the canonical frontend.

The canonical backend entrypoint is `backend/main.py`. OpenAPI is available locally at `/docs`.

## Core Routes

### PDF ingestion

- `POST /api/process-pdfs`
  - ingest one or more PDFs
  - extract highlights
  - persist generated artifacts locally
  - optionally sync to Supabase if configured

- `POST /api/analyze-colors`
  - inspect uploaded PDFs for detected highlight colors

### Highlights

- `GET /api/highlights`
  - list highlights
  - supports cached/local loading flows

- `POST /api/highlights`
  - create a highlight manually

- `PATCH /api/highlights/{highlight_id}/color-label`
  - update color label metadata

- `PUT /api/highlights/{highlight_id}/color`
  - update a highlight color

- `DELETE /api/highlights/{highlight_id}`
  - delete a highlight

- `GET /api/highlights/search`
  - fuzzy search and filter highlights

- `POST /api/group-highlights`
  - semantic grouping helper for definitions and examples

- `PUT /api/keyterms/{term_id}`
  - save keyterm descriptions and highlight selections

### Clusters

- `POST /api/clusters`
- `GET /api/clusters`
- `GET /api/clusters/{cluster_id}`
- `PUT /api/clusters/{cluster_id}`
- `DELETE /api/clusters/{cluster_id}`
- `POST /api/clusters/{cluster_id}/highlights`

### Spaces

- `POST /api/spaces`
- `GET /api/spaces`
- `GET /api/spaces/{space_id}/highlights`
- `POST /api/spaces/{space_id}/highlights`

### Sources and document content

- `GET /api/source/list`
  - list processed sources with counts

- `GET /api/source/{source_hash}`
  - return extracted source content for a processed document

- `GET /api/document/{pdf_hash}/full-structure`
  - return document structure details

### Export

- `GET /api/download-excel`
  - export the current highlights workbook

### Related articles

- `POST /api/arxiv/related-articles`
  - optional related-paper search using fallback extraction or Hugging Face Phi-4 if configured

## Stability Notes

- the public goal is to stabilize this API surface around the canonical frontend
- experimental or migration routes should be documented before being treated as public contract
- optional integrations must not change baseline local behavior
