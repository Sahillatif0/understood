# Understood

**Understand a codebase, follow the source, and review what changes.**

Understood is a local workspace for exploring unfamiliar repositories. Ask a question, inspect the lines behind the answer, and practice what you learned. Save important rules when you need to review them across revisions.

## At a glance

- **Ask** questions about a repository and follow citations back to source.
- **Explore** features, files, dependencies and entry points.
- **Learn** through source-backed lessons and practice.
- **Changes** compares snapshots and tracks rules across revisions.

### Screenshots and design

The architecture explorer below shows an earlier version of the application. The current interface has since changed.

![Earlier Understood architecture explorer showing files and their relationships](docs/screenshots/explorer.png)

The following images are design mockups for the field guide experience, not screenshots of the running application.

| Feature atlas concept | Follow the request concept |
| --- | --- |
| ![Feature atlas design mockup](design/new-design/Understood%20-%20Feature%20Atlas.png) | ![Follow the request design mockup](design/new-design/Understood%20-%20Follow%20the%20Request.png) |

See also the [journey map](design/new-design/Understood%20-%20Journey%20Map.png), [prediction lab](design/new-design/Understood%20-%20Prediction%20Lab.png), and [compare outcomes](design/new-design/Understood%20-%20Compare%20Outcomes.png) mockups.

**New here?** Start the local stack below, then click **Open booking rules demo**. You can compare two real indexed sample snapshots in the app without a GitHub login, repository permissions, or a model key. Follow the [developer beta guide](docs/DEVELOPER_BETA.md).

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

Start the ingestion worker from a separate terminal.

```shell
cd apps/api
uv run --locked python -m app.ingestion.worker
```

Start the web workspace from another terminal.

```shell
cd apps/web
npm ci
npm run dev
```

### Index a local Git working tree on Windows

Run the API and ingestion worker inside a WSL2 Linux distribution. Keep the
repository to be indexed on the Linux filesystem, for example
`/home/you/projects/my-repository`. Native Windows local registration is
disabled. GitHub imports remain available on Windows.

1. In PowerShell, check `wsl --list --verbose`. Use a distribution listed as
   version 2. In the Linux terminal, confirm that `git`, `uv`, and a Linux
   Python 3.12–3.14 interpreter are available. If using Docker Desktop for
   PostgreSQL, enable WSL integration for the distribution.
2. In the Linux checkout of Understood, start PostgreSQL with
   `docker compose up -d --wait db`. In its root `.env`, configure
   `UNDERSTOOD_LOCAL_REPOSITORY_ROOTS=["/home/you/projects/my-repository"]`
   with the exact canonical Git root (use `git rev-parse --show-toplevel`
   from the target repository). The target needs an initial commit.
3. From `apps/api` in WSL, run `uv sync --locked` and
   `uv run --locked alembic upgrade head`. Start the API and worker using the
   commands above in separate Linux terminals. If WSL picked up a Windows
   interpreter or an existing Windows virtual environment, point
   `UV_PROJECT_ENVIRONMENT` to a new Linux directory and run
   `uv sync --locked --python /usr/bin/python3` with a supported interpreter.
4. Start the web workspace and open `http://localhost:3000` in the Windows
   browser. In **Local repository**, select the approved root, acknowledge
   local access and index it. Use **Refresh worktree** to index later edits.
   Use **View snapshot** to inspect earlier indexed source and explanations.
   Repository source sharing is a separate control and defaults to disabled.

Set `UNDERSTOOD_ALLOW_SOURCE_SHARING=false` for offline verification. Keep
the same setting in both API and worker environments.

Open `http://127.0.0.1:3000` and import a public GitHub repository. After indexing, choose a starting question or follow an entry point from the project overview.

- **Ask** explains code at your chosen depth. Inspect a citation, ask a follow-up or save a lesson.
- **Explore** brings together features, Code Guide, files, dependencies and source search.
- **Changes** compares revisions. Open **Tracked Rules** to check saved source excerpts and changes in direct dependencies. See the [rule walkthrough](docs/WATCHED_BEHAVIORS.md).
- **Learn** combines a project learning path, indexed programming concepts and practice. The path links documented journeys and detected entry points to their sources. Choose a concept to read a source-backed lesson, change its depth, try an exercise or ask a question about the selected code. Progress and review suggestions use recorded project activity. Generated explanations are optional and depend on the configured model and source-sharing settings.

Learning examples are selected when a snapshot is indexed. Refresh a repository to
apply newer source-selection improvements to a new snapshot. Documentation,
inferred relationships and generated explanations are identified separately from
verified source excerpts, and a partial index may omit relevant examples.

In Learn, use **Concepts** to explore prerequisites and examples, **Learn from
changes** to compare snapshots, and **Practice** for source-based questions and
quizzes. Progress distinguishes opening a lesson from evaluated practice. The
exercise evidence panel explains the criteria and limits behind its status and
review suggestions. Asking about a lesson carries the source location as a
preference, which can be changed in the question composer.

Deleting a project removes its indexed revisions and clears its rules and saved lessons in the current browser. Other browser profiles retain their local copies.

Understood analyzes Python, JavaScript, JSX, TypeScript and TSX without executing repository code. Static imports, inferred calls and unresolved references have separate provenance. Assessment categories depend on the patterns found in the snapshot. Python supports Explain, Predict, Debug and Defend when evidence is available. JavaScript and TypeScript support Explain and Defend for recognized syntax.

Keyword search and extractive answers work locally. To enable model answers or semantic retrieval, set `UNDERSTOOD_MODEL_BASE_URL` to an OpenAI-compatible base URL and set `UNDERSTOOD_CHAT_MODEL` or `UNDERSTOOD_EMBEDDING_MODEL`. Set `UNDERSTOOD_MODEL_API_KEY` if the endpoint requires it. Setting `UNDERSTOOD_ALLOW_SOURCE_SHARING=true` allows selected source excerpts to be sent to that endpoint.

To use Groq for generation while keeping a different embedding provider, set `UNDERSTOOD_CHAT_BASE_URL=https://api.groq.com/openai/v1`, `UNDERSTOOD_CHAT_MODEL=openai/gpt-oss-120b`, and `UNDERSTOOD_CHAT_API_KEY` in the local `.env`. Keep the key private and leave the existing `UNDERSTOOD_MODEL_*` and embedding settings unchanged. The source-sharing opt-in applies to both providers.

### Connect a ChatGPT plan for Ask

The optional ChatGPT provider requires a separate local sign-in and permission to share selected source excerpts. In the root `.env`, set `UNDERSTOOD_V3_GENERATION_PROVIDER=chatgpt`, `UNDERSTOOD_ALLOW_SOURCE_SHARING=true`, and `UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING=true`. Set `UNDERSTOOD_CHATGPT_MODEL` to a model available to your account. Then run from `apps/api`:

```shell
uv run --locked python -m app.intelligence.chatgpt sign-in
uv run --locked python -m app.intelligence.chatgpt models
```

Complete the browser authorization, then restart the API after changing `.env`. The sign-in is separate from other ChatGPT sessions. If Ask reports that sign-in is required, run the sign-in command again. Use `uv run --locked python -m app.intelligence.chatgpt sign-out` to disconnect locally.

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

Use a fresh disposable local database to [run the real-stack beta smoke test](docs/DEVELOPER_BETA.md#verify-a-fresh-install). It exercises the web app, API, worker, and database without GitHub or model calls.

The six-file evaluation fixture matched all eight labeled symbols and four local relationships. Keyword search reached Recall@5 of 1.000 and MRR@5 of 0.867 across five labeled queries. [Evaluation and limitations](docs/evaluation.md)

See [architecture](docs/architecture.md), [engineering decisions](docs/engineering-decisions.md), [security](docs/security.md), [case study](docs/portfolio-case-study.md), [implementation roadmap](IMPLEMENTATION.md) and [progress](PROGRESS.md).
