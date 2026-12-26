# Understood local release plan

The first release is a single-user workspace on loopback. A new user should be able to run the booking demo, inspect cited source, practice, compare two revisions and export a review without signing in or paying a provider. Optional AI must respect both workspace and repository consent.

## Local beta verification

The Windows install check used the source ZIP built from `b2753a7`. The [quickstart](QUICKSTART.md) covers installation, backups and recovery. The archive needs internet access for dependencies and the database image. The booking demo runs without a model account.

| Check | Local result |
| --- | --- |
| Clean installation | Verified SHA-256 and the 261-file manifest, then launched the extracted copy with Docker Compose, Python 3.14 and Node 24. |
| Backup and restart | Restored a PostgreSQL dump into an empty database and checked both snapshots and the graded attempt. Restarted with `--skip-build --external-db`. The web proxy returned a repository name changed only in the restored copy. Shutdown released both application ports. |
| Database and API | PostgreSQL 17 upgrade, schema check, downgrade and second upgrade passed. The API suite passed 685 tests on Windows. The three optional harness cases and four Linux worktree cases passed separately with the harness installed and in Ubuntu WSL respectively. |
| Web | Production build, type checking, 127 unit tests and six Chromium suites passed. Provider setup passed at 320, 360 and 1280 pixels. Biome reported 115 warnings across the app and none in the provider settings component. |
| Real browser flow | Indexed both demo revisions, reviewed the cutoff, exported the Markdown history, followed a citation, and submitted an assessment through the running API and worker. |
| Providers | Verified the web proxy, Windows credential storage, endpoint binding, switching, disconnect and offline lock with a temporary loopback model catalog. No paid or live provider accounts were tested. |
| Other checks | 24 launcher and packaging tests passed. All 10 offline benchmark tests passed on Windows and on Ubuntu WSL with the release dependencies. |

## Build a candidate

Run `python -m unittest discover -s scripts` and `python scripts/package_release.py` from the checkout. The packaging script reads committed files at `HEAD`. It writes `artifacts/understood-local.zip` and `artifacts/understood-local.zip.sha256`. Compare the archive hash with the checksum before extraction. The checksum detects corruption. Distribution still needs a trusted channel.

Repeat the [browser check](../README.md#verify) from the checkout against the extracted app with a fresh database. Confirm the [CI workflow](../.github/workflows/ci.yml) passes on the intended release commit before publishing.

## Project review

The review follows the main data flows from import through practice and export. It covers the product code, tests, migrations, build workflow and setup guides. Historical design studies, local operator scripts and personal configuration are outside the release.

| Priority | Finding and evidence | Change and acceptance check |
| --- | --- | --- |
| P0 | Provider test and save in `experience/provider_routes.py` reuse a saved key after a URL edit. | Bind keys to normalized endpoints. Test that an edit without fresh credentials sends nothing. |
| P0 | Saved providers inherit environment embedding settings. The image path checks only the environment. Switching profiles can discard the sharing checkbox. | Make the effective destination and consent explicit. Verify offline, local and hosted switches, including a disabled global setting. |
| P0 | `ingestion/worker.py` embeds the newest publication even after a lost claim and applies the local-only permission check to GitHub jobs. | Embed just the claimed publication. Test lost leases, reused snapshots, local consent, GitHub and the offline demo with fakes. |
| P0 | The ChatGPT status check looks for a different filename than the sign-in CLI writes. The settings menu requires an imported project. | Check the saved session without making network calls. Make setup available on first launch and exercise it in a browser. |
| P1 | Projection repair keeps stale chunks on insert conflicts. Semantic investigation fetches entire files per chunk. | Rebuild only the affected version and project just the columns needed for ranking. Verify stale rows disappear and search order is stable. |
| P1 | Reopening a historical lesson replaces its only exploration timestamp past the snapshot cutoff. Module quizzes sample edges before path filtering. | Preserve historical activity. Derive distractors from complete dependency sets for selected paths. Test two snapshots and a graph over 200 edges. |
| P1 | Cached answers return before usage recording. Investigation sets the request deadline for only one adapter. | Record cache hits with no new tokens and propagate the same deadline to supported generators. |
| P1 | The README requires three terminals and CI omits benchmark tests. | Provide one local launch command, a clean source package and a fresh-install check. Gate releases on migrations, API and web tests, benchmarks, a production build and browser smoke tests. |

## Release sequence

1. Bring the existing provider work under version control in small units. Isolate test credentials, repair endpoint and consent handling, and test the provider lifecycle.
2. Repair indexing, investigation, lessons and assessments with focused regression tests. Preserve the existing parser, citation checks and offline fallback.
3. Make the first launch reproducible, document local data and recovery, and run the release checks against a disposable database.
4. Package tracked runtime files from a clean revision. Verify the package starts independently and excludes credentials, local tooling and development history.

## Follow-up work

- Evaluate whether regenerated equivalent quizzes should count once towards mastery. Agree on a question identity and compare historical scores before changing existing progress.
- Measure vector-search latency on large projects before adding a database vector index. The optional extension alone does not accelerate the current Python scoring path.
- Keep prior milestone notes for provenance, but give users one setup guide and one release checklist. Exclude prototypes, evaluation captures and operator scripts from the download.
- Validate individual live provider accounts with owner-approved test credentials before advertising model-specific compatibility. A successful catalogue request alone cannot prove generation access.
- A hosted edition needs accounts, per-user data isolation, worker isolation, quotas and an operational recovery process. Commercial terms, support commitments and distribution rights require owner decisions before sale.
