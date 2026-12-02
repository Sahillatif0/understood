# Understood

**Build it. Understand it. Own it.**

Understood helps developers learn the architecture and engineering concepts behind the software they build. The foundation includes a FastAPI service, PostgreSQL migrations, a Next.js scaffold, and a CLI for inspecting real Git snapshots. Python static analysis exposes symbols, signatures, imports and diagnostics for the next indexing stage.

## Run locally

Install Git, Docker with Compose, Python 3.12–3.14, uv and Node.js 22 or later. Start the database and API from the repository root.

```shell
docker compose up -d --wait db
cd apps/api
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the API documentation at `http://127.0.0.1:8000/docs`. `/healthz` checks the API process and `/readyz` checks database connectivity. For custom DB settings copy `.env.example` to `.env` at the repository root. Keep the Compose password and `UNDERSTOOD_DATABASE_URL` in sync, using the `postgresql+psycopg` driver. The defaults are for local development. Stop the database with `docker compose stop db`.

Run the web scaffold from a separate terminal.

```shell
cd apps/web
npm ci
npm run dev
```

The local page is at `http://127.0.0.1:3000`.

## Inspect a commit

Run these commands from `apps/api`.

```shell
uv run --locked python -m app.ingestion github https://github.com/psf/black
uv run --locked python -m app.ingestion local /path/to/trusted/git/repository --ref HEAD
```

The GitHub command accepts an optional `--branch`. Both commands print the resolved SHA, branch when available, and eligible file paths, languages and content hashes. Local imports read committed Git objects. GitHub imports read generated source archives, so Git export attributes can affect the inventory. File exclusions and signature-based secret filtering are best effort. The CLI prints inventory metadata and keeps source in memory. It requires neither a running database nor model credentials.

## Verify

From `apps/api`, run `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked pytest`. Set `UNDERSTOOD_TEST_DATABASE=1` in your shell to include the integration test against the migrated local PostgreSQL database.

From `apps/web`, run `npm run lint`, `npm run typecheck` and `npm run build`.

See [architecture](docs/architecture.md), [implementation tasks](IMPLEMENTATION.md) and [handover](PROGRESS.md) for the current scope, design and next checkpoint.
