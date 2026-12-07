# V4 Batch B offline review

Use the same prerequisites as the [Batch A runbook](V4_BATCH_A_REVIEW.md). The fixture writes commits for Field Notes (Python) and Dispatch Desk (TypeScript), creates an isolated PostgreSQL schema and uses the existing index writer. It keeps remote source sharing off. The fixture does not run its sample applications.

Start the fixture API from the repository root.

```powershell
docker compose up -d --wait db
$env:PYTHONPATH = (Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_fixture_server.py --output test-results/v4/batch-b --port 18007
```

Build and start the web app in another window.

```powershell
Set-Location apps/web
$env:UNDERSTOOD_API_ORIGIN = 'http://127.0.0.1:18007'
node node_modules/next/dist/bin/next build --webpack
pnpm run start --port 13020
```

Run the browser verification from the repository root. It records screenshots and a WebM interaction recording under the output directory.

```powershell
python apps/web/tests/v4_teaching_smoke.py --all-pages --adaptive --web http://127.0.0.1:13020 --output test-results/v4/batch-b/browser
node --experimental-strip-types --test apps/web/tests/field-guide-evidence.test.mjs apps/web/tests/v4-teaching-strategies.test.mjs
```

## Manual review

- In Field Notes, open the Today recommendation. Compare active and archived sample notes while switching the earlier and selected rules. On step two, replay sorting and pause movement. Make an incorrect prediction and check that the explanation connects the note's label to the rule before describing the outcome.
- Switch from Simple to Detailed to Technical. Check that the selected rule and step stay fixed, the comprehension annotations agree with the displayed rule, and the earlier and selected source open on their own revisions. Save a prediction if desired and review it in Knowledge. The assessment applies to that specific exercise.
- Open **Ask the field guide**. Choose a different analogy or experiment. Try both branches of request, filtering, permission, storage, queue, comparison, cache and recovery examples. Those examples teach general behavior. The same controls on a repository page do not establish that the repository uses those exact rules.
- In Dispatch Desk, inspect the indexed request and its normalization implementation. Contrast the bounded queue-count and cache examples with actual source. The remote status handler reads an environment variable and calls an external URL. The index cannot establish the configured server or runtime behavior.
- Open **Show the actual code** and verify the selected project and revision. Try a follow-up to an indexed feature with the provider disabled. Existing source-based question behavior remains available. Model-assisted **Suggest from source** requires the existing source-sharing permission and provider setup. The model can choose only a built-in example ID.

## Scope

Field Notes has a source-established, bounded simulation. The TypeScript feature views retain static traces and indexed source, and their general experiments do not stand in for observed execution. The catalog covers six initial examples and adds cache and recovery illustrations. Existing architecture and execution views continue to provide component relationship and source navigation. Generic examples save only a local practice result. The source-backed filter can record a scored attempt in the existing learning activity and review pipeline when the exact comprehension is indexed.

The structured selector was tested offline. Its output is limited to a catalog ID, with static configuration and deterministic transitions. It does not generate arbitrary lesson configurations or repository-specific prose. The existing question endpoint handles explicit follow-ups. A live semantic-quality assessment, broader adaptive use of server learning history, independent acceptance and human learning outcomes remain open. The six Milestone 9 pilot requests remain reserved.

The TypeScript fixture uses one route per module. In a preliminary fixture with four route declarations in one file, the existing capability discovery associated multiple routes with the same handler. Batch B leaves that resolver behavior unchanged. The feature trace and the general experiments remain separate.
