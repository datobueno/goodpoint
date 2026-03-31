# Publishing Strategy

The repository is being prepared so it can be published in one of two ways:

## Option A: Publish This Repository

Use this option only after auditing:

- git history for secrets
- private file names and paths
- generated or personal documents
- internal-only notes or experiments

## Option B: Publish A New Clean Repository

This is the safer default if there is any doubt about repository history.

Recommended process:

1. finish cleaning the working tree
2. verify docs, CI and license
3. copy only the canonical app surface and public docs into a new repository
4. use `bash scripts/export_public_repo.sh /path/to/new-repo` to generate the public baseline
5. tag the first public release there

## Current Recommendation

Default to publishing a new clean repository from this working tree unless a deliberate history audit proves the current git history is safe to expose.
