# Understood developer beta

Use this build locally to answer questions about a repository and review changes
to product behaviors. It is designed to complement your coding tools.

## Try the demo

1. Follow the [local setup](../README.md#run-locally). Run the database, API,
   worker, and web app. You do not need to create an `.env` or add a model key
   for the demo.
2. At `http://127.0.0.1:3000`, choose **Open booking rules demo**. If there is
   already an open project, find it under **Import project**.
3. In Ask, try a suggested question and open a citation. Choose **Review sample rules**, then **Load sample rules**, then **Index sample update**.
4. Choose **Compare all with latest**. The booking cutoff changes from 60 to
   30 minutes (**Needs review**); the party-size evidence moves down two lines
   unchanged.
5. Open **Review newer snapshot** on the booking rule. Update its expected
   behavior and example, pin lines 3–7, and choose **Behavior change confirmed**
   once you verify the source. Export Markdown to inspect both reviews and
   the exact source they used.

The sample is synthetic and never sends code to GitHub or a model provider.
It uses the same worker, snapshot storage, source inspection, and evidence
comparison as other repositories.

## Try it on a project you maintain

- Import a public GitHub repository, or register an approved local Git
  working tree. On Windows, use the README’s WSL2 setup for local working trees.
- Start with one behavior you would notice if it changed, such as how the app
  handles duplicates or when it closes bookings. Pin the code that implements
  the rule, not only a label or a configuration menu.
- After a change, re-index or refresh the worktree and compare. Use the snapshot
  selector if you need to open older code. Keep earlier evidence when approving
  new behavior. Try three meaningful rules before adding the whole codebase.

## Recover from common issues

- **Index queued:** Start the ingestion worker and keep it running. If an
  indexing job fails, use **Retry indexing** in the workspace.
- **Cannot connect:** Check the API at `/healthz`, then PostgreSQL via
  `/readyz` on port 8000. Run migrations before opening the workspace.
- **No newer snapshot:** Wait for indexing to finish. On an unchanged branch,
  re-indexing does not create a new revision. The same applies if the worktree
  did not change.
- **Missing source or multiple matches:** Choose a better evidence range in
  the newer revision. “Evidence unchanged” means the excerpt still matches,
  not that the whole application behavior was tested.

## What this beta does not do

- Rules stay in this browser. Markdown export is a readable record, not an
  import format or backup of the workspace. Export anything important before
  clearing browser data. Treat exports like source code.
- Comparisons run on demand. There are no review notifications, shared rule
  accounts, PR checks, or automatic test execution.
- The stack is for a single user on localhost. Do not expose its API directly
  to the internet or use it as a hosted multi-tenant service.

## Verify a fresh install

With a fresh disposable database, run migrations and start the API, worker, and
web app per the README. In a separate terminal from the repository root:

```shell
python -m pip install playwright==1.62.0
python -m playwright install chromium
python apps/web/tests/beta_demo_browser.py
```

The smoke test saves sample rules, indexes a second snapshot, checks which rule
the app flags, records a human review using the browser, and reads the
downloaded export. It changes only the disposable local test database and
browser session.
