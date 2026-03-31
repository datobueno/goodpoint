# Contributing

Thanks for contributing to Highlights Clean.

## Scope

This project is still being cleaned up for public release, so changes should stay focused and well-documented.

Preferred contribution types:

- bug fixes
- documentation improvements
- setup and reproducibility fixes
- API contract cleanup
- frontend and backend consistency improvements

## Ground Rules

- Keep changes minimal and reviewable.
- Do not commit generated files, user PDFs, secrets or local caches.
- Update docs when behavior or setup changes.
- Avoid introducing mandatory third-party services for core local usage.

## Development

Frontend:

```bash
yarn install
yarn dev
```

Backend:

```bash
./start_backend.sh
```

## Pull Requests

Please include:

- what changed
- why it changed
- any API or setup impact
- how you validated the change

## Areas Under Cleanup

Some legacy files still exist in the repo. Unless a PR is specifically about migration or archival, contributors should prefer the canonical app surface documented in the README.

