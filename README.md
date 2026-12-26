# Understood

**Understand a codebase, follow the source, and review what changes.**

Understood is a local workspace for exploring unfamiliar repositories. Ask a question, inspect the lines behind the answer, and practice what you learned. Save important rules when you need to review them across revisions.

## At a glance

- **Ask** questions about a repository and follow citations back to source.
- **Explore** features, files, dependencies and entry points.
- **Learn** through source-backed lessons and practice.
- **Changes** compares snapshots and tracks rules across revisions.

### Screenshots

The dashboard and Ask workspace with the booking rules demo in light mode.

![Understood dashboard in light mode](docs/screenshots/dashboard-light.png)

![Ask workspace in light mode](docs/screenshots/ask-light.png)

## Run locally

This beta is for one user on loopback. Install Python 3.12 through 3.14, uv, Node.js 22+ with npm, and Docker with Compose. Start Docker and connect to the internet for installation. Git is required for local repository imports.

From the repository root or extracted ZIP folder, run the following command with `python3` if needed.

```shell
python launch.py
```

Open <http://127.0.0.1:3000> and choose **Open booking rules demo**. The [quickstart](docs/QUICKSTART.md) takes you from a cited answer through practice, comparison and Markdown export without an account or model key.

Press Ctrl+C to stop the web app, API and worker. Run `docker compose stop db` to stop the default database and retain its data. After a successful build, restart with `python launch.py --skip-build`. Compose accepts only the local URL in `.env.example` with an optional password change. See [database setup](docs/QUICKSTART.md#choose-the-database) for custom passwords.

For any other database, set `UNDERSTOOD_DATABASE_URL` in the launcher shell and run `python launch.py --external-db`. Keep both on every restart, including `python launch.py --external-db --skip-build`. Verify the target first. Every launch runs migrations.

See the [beta guide](docs/DEVELOPER_BETA.md) for public GitHub imports, approved local roots and troubleshooting. Use **Browse folders** on Windows, macOS or Linux to preview a trusted project with or without Git.

## Explore a project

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

## Optional providers

Open **Settings** before or after import. A saved active profile overrides provider defaults in `.env`. Leave the embedding model blank to disable embeddings. Review [sharing permissions and credential storage](docs/security.md) before sending source to a provider.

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

For a browser smoke test, launch against a fresh disposable database. From the repository root in a second terminal, run the following commands in a test environment.

```shell
python -m pip install playwright==1.62.0
python -m playwright install chromium
python apps/web/tests/beta_demo_browser.py
```

The test exercises the booking demo through review and export. See the [local release plan](docs/LOCAL_RELEASE.md) for release priorities.

## Package the local beta

Run `python scripts/package_release.py` from the Git checkout. It packages selected files from HEAD into `artifacts/understood-local.zip` and writes `artifacts/understood-local.zip.sha256`. Commit intended changes before packaging.

The six-file evaluation fixture matched all eight labeled symbols and four local relationships. Keyword search reached Recall@5 of 1.000 and MRR@5 of 0.867 across five labeled queries. [Evaluation and limitations](docs/evaluation.md)

See [architecture](docs/architecture.md), [engineering decisions](docs/engineering-decisions.md), [security](docs/security.md), [case study](docs/portfolio-case-study.md), [implementation roadmap](IMPLEMENTATION.md) and [progress](PROGRESS.md).
