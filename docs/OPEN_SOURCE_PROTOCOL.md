# Open Source Protocol

This repository follows these publication and maintenance rules.

## Core Principles

- One canonical app surface.
- One documented local setup path.
- No required closed service for baseline use.
- No personal data, secrets or generated user artifacts in the public repo.
- Public documentation evolves with the code.

## Source Of Truth

- `src/` is the official frontend source.
- `backend/` is the official backend source.
- root shims such as `app.py` exist only for compatibility during transition.
- generated runtime files are not source of truth.
- prototype or migration-only surfaces do not remain in the canonical app path.

## Change Discipline

- Every functional change updates the relevant docs.
- API changes must update the frontend client and public API notes.
- Optional integrations must fail gracefully when not configured.
- Generated outputs, PDFs and local caches must never be committed.

## Contribution Workflow

- Small, focused changes over broad rewrites.
- Public issues for roadmap and bugs.
- Pull requests with clear scope, rationale and validation notes.
- Architectural decisions documented when they affect structure or contracts.

## Release Discipline

Before a public release:

- the repo has a root `AGPL-3.0-or-later` license
- setup docs are accurate
- CI checks pass
- secrets and private assets have been audited
- changelog and release notes are updated

## Security

- report vulnerabilities privately before public disclosure
- never post tokens, credentials or private documents in issues
- treat third-party services as optional adapters, not trusted core dependencies
