# History Audit

## Summary

The current git history should be treated as internal development history, not as a clean public history.

## Findings

- recent commits include removals of internal tooling folders such as `.ai/`, `.claude/`, `.codex/` and `.cursor/`
- historical commits include internal specs, agent prompts and local workflow files that are not part of the canonical public surface
- the working tree is now being cleaned into a publishable state, but the old commit history still reflects private development scaffolding

## Recommendation

For the first public release, publish a new clean repository from the current working tree instead of exposing the full existing git history.

## Public Export Scope

The public repository should contain only the canonical application and publication files:

- frontend source in `src/`
- backend source in `backend/`
- optional compatibility shims such as `app.py` and `api_models.py`
- project configuration such as `package.json`, `yarn.lock`, `vite.config.ts`, `tsconfig*.json`, `tailwind.config.js`, `postcss.config.js`
- open source docs and governance files
- selected scripts needed for local development and validation

It should exclude:

- `.env*`
- `generated/`
- `temp_pdfs/`
- `node_modules/`
- `dist/`
- `storybook-static/`
- local agent/tooling folders such as `.agents/`, `.codex/`, `.claude/`, `.cursor/`, `.ai/`
- internal specs and scratch files not required for public onboarding
