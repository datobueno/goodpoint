# Public Release Checklist

Use this checklist before making the repository public or tagging a release.

## Repository Hygiene

- README reflects the current product, not a retired prototype.
- A root license has been added.
- Legacy surfaces are marked or removed.
- No local absolute paths remain in source or docs.
- No generated user data or private PDFs are tracked.

## Reproducibility

- Local setup works from documented commands.
- Optional integrations do not block startup.
- Environment variables are documented in `.env.example`.
- One package manager is documented as canonical.

## Quality

- Frontend build passes.
- Backend boots and exposes `/docs`.
- Critical API routes match frontend callers.
- Smoke checks or tests cover the main workflow.

## Open Source Readiness

- Contributing, governance, security and code-of-conduct docs exist.
- Issue and PR templates exist.
- Changelog or release notes are ready.
- Public roadmap is visible.

## Publication Audit

- no secrets in source
- no secrets in git history
- no personal data in tracked files
- no internal-only docs exposed unintentionally

