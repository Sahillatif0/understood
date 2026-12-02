# Progress and handover

The requested checkpoint covers Phase 0 and Phase 1 tasks 1.1–1.2 in [IMPLEMENTATION.md](IMPLEMENTATION.md). The product specification is [plan.md](plan.md).

## Completed

- Phase 0. FastAPI and Next.js workspaces, dependencies and lockfiles, local PostgreSQL with Compose, and CI jobs. Migration `0001` creates workspaces, repositories, repository versions and source files.
- Phase 1.1. The GitHub and trusted local CLI entry points return a commit-pinned inventory with language, content hashes, file exclusions and limits.
- Phase 1.2. The parser boundary exposes scoped symbols, spans, signatures, imports and diagnostics. The Python adapter is registered and covered by fixtures. Other source languages are discoverable and return an unsupported-parser result.

## Implementation decisions

- Use one local PostgreSQL database and a future worker from the same API codebase. Hold data in a version until the stage transaction publishes it.
- Persist source for the exact eligible text analyzed. GitHub archives may honor export attributes. Local imports use raw Git blobs and require an operator-selected SHA-1 repository.
- Use GitHub APIs anonymously against fixed HTTPS origins. Rate limits may block public ingestion. Secret filtering covers common names and token signatures. It is heuristic.
- Keep parser contracts transport-independent. File-local identifiers are stable across unrelated line edits and scoped by repository version when persisted. Import facts establish syntax. Resolution and framework inference happen downstream.

## Next checkpoint

1. Implement task 1.3. Create or retrieve the workspace with slug `local`, add the `ingestion_jobs` migration, and add a PostgreSQL worker. Claim with a lease and token. Check the token at publication. Persist `Snapshot` and `SourceFile` from `app.ingestion.models` through the existing SQLAlchemy models. Use the canonical `source_key` and SHA uniqueness and keep the previous published version available during retries.
2. Test two workers claiming jobs, repeat SHA ingestion, lease expiry, failed imports, and repository deletion racing publication. Keep failures actionable and exclude raw source and secrets from logs.
3. In 1.4, add JS/TS adapters to `app.parsing.service`. Persist symbols, resolve references conservatively and leave unresolved dependencies explicit. Then build and test the repository-to-graph flow in 1.5–1.6.

Phase 2 and later remain pending. Current import commands inspect snapshots in memory. Job progress, repository REST operations, symbol persistence and the graph are still Phase 1 work.

## Verification

- Ruff lint and formatting checks passed. All 22 tests passed on Python 3.13 and 3.14, including PostgreSQL integration.
- Compose validation, migration upgrade/downgrade/upgrade and Alembic schema drift check.
- Live public ingestion of `psf/black` at `70fef343170b74d2984c372f4ec221c4fe6c859e` returned 524 eligible files.
- Biome, strict TypeScript and the production Next.js build passed. The installed package versions matched the lockfile, including a lockfile check for Linux-specific binaries.
- GitHub Actions is configured for both workspaces. Verification ran locally.

The repository metadata was created under the earlier sandbox user. On this machine, use `git -c "safe.directory=E:/Coding/Github Projects/understood" status` if Git reports dubious ownership. The configured author and global Git configuration were preserved. No remote was configured or pushed.
