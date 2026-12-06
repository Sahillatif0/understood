# Offline Field Guide review

Use the prepared Windows workspace and its isolated Linux Docker fixture. The review preserves the existing Git files and staging state. It uses no provider calls, GitHub fetch, dependency installation or source sharing.

## Check the running environment

- Open [Understood](http://127.0.0.1:13018). The UI uses the [isolated fixture API](http://127.0.0.1:18005/api/v1/repositories).
- The `understood-m5-linux` container serves the API and reads only the approved `/tmp/understood-m5-controlled` repository. Its isolated PostgreSQL container is `understood-m5-db`. Leave the API running and start a worker for each review job only when instructed.
- In PowerShell at the repository root, run the following. The environment file is already provisioned and must stay local.

```powershell
$api = 'http://127.0.0.1:18005/api/v1'
$workerEnv = Join-Path $env:TEMP 'understood-m5-container.env'
docker ps --filter name=understood-m5 --format '{{.Names}} {{.Status}}'
Invoke-RestMethod "$api/experience/settings"
Invoke-RestMethod "$api/local-repository-access"
Test-Path -LiteralPath $workerEnv
```

The settings should show source sharing disabled and no chat or embedding model. The approved roots should contain only the fixture path. If the prepared containers stopped, restart them and start the API in a separate PowerShell terminal. The container's host port is bound to loopback.

```powershell
docker start understood-m5-db understood-m5-linux
$workerEnv = Join-Path $env:TEMP 'understood-m5-container.env'
docker exec --env-file $workerEnv -w /runtime/understood/apps/api understood-m5-linux /opt/understood-venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

If the web process needs restarting, use these commands in a separate terminal at the checkout root.

```powershell
Set-Location apps/web
$env:UNDERSTOOD_API_ORIGIN = 'http://127.0.0.1:18005'
node node_modules/next/dist/bin/next build --webpack
node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 13018
```

## Indexing and recovery

Keep the browser open and this PowerShell terminal at the checkout root. The helper checks the approved root and sharing gates, processes only the requested local job, and rolls back if a different job is first in the queue.

```powershell
function Invoke-ReviewWorker {
    Get-Content -Raw apps/web/tests/field_guide_worker.py |
        docker exec -i --env-file $workerEnv -w /runtime/understood/apps/api understood-m5-linux /opt/understood-venv/bin/python - @args
}
function Get-ReviewRepository {
    (Invoke-RestMethod "$api/repositories") |
        Where-Object name -EQ 'understood-m5-controlled'
}
$original = (Get-ReviewRepository).latest_version
$original | Select-Object id, branch, commit_sha, snapshot_hash
```

1. Expand **Latest index** in the browser and click **Refresh worktree**. Confirm **Index queued** and that the displayed snapshot is unchanged.
2. Run the following. During the 15-second hold, confirm **Indexing · fetching** and the same displayed snapshot. When the worker returns, confirm **No changes to index**. The API should report `succeeded` and the original snapshot ID.

   ```powershell
   $job = (Get-ReviewRepository).latest_job.id
   Invoke-ReviewWorker process $job --hold 15
   Invoke-RestMethod "$api/ingestion-jobs/$job"
   (Get-ReviewRepository).latest_version.id -eq $original.id
   ```

3. Click **Refresh worktree** again to enqueue a fresh job. The next command uses the real claim and failure handling with a controlled scanner error. Confirm **Indexing failed** and the previous snapshot and source remain available.

   ```powershell
   $job = (Get-ReviewRepository).latest_job.id
   Invoke-ReviewWorker process $job --hold 8 --fail
   Invoke-RestMethod "$api/ingestion-jobs/$job"
   (Get-ReviewRepository).latest_version.id -eq $original.id
   ```

4. Run `Invoke-ReviewWorker add-probe`, then click **Refresh worktree**. Run the following. The fixture has the same HEAD. The probe adds one source file and publication should advance to a different worktree ID only after the worker completes. Find `field_guide_work_review_probe.py` in Advanced Files on the new snapshot.

   ```powershell
   $job = (Get-ReviewRepository).latest_job.id
   Invoke-ReviewWorker process $job --hold 15
   Invoke-RestMethod "$api/ingestion-jobs/$job"
   (Get-ReviewRepository).latest_version.id -ne $original.id
   ```

5. Run `Invoke-ReviewWorker remove-probe`. Click **Refresh worktree**, then run the following to restore the original publication. The helper removes only its own probe. The existing staged and unstaged fixture changes stay in place.

   ```powershell
   $job = (Get-ReviewRepository).latest_job.id
   Invoke-ReviewWorker process $job --hold 0
   (Get-ReviewRepository).latest_version.id -eq $original.id
   ```

## Source, graph and motion

- **Changes.** Select earlier worktree `e27b9ba02c` and target `5b5f7ae1c1`, both at HEAD `3cfd0139c9`. The **Before** excerpt contains `if note["published"]`; **After** contains `if not note["published"]`. At 1440 and 1280 px, tab to **Wrap source lines** and use Space to toggle. The connected source excerpts should wrap by default and scroll independently in unwrapped mode. Continue tabbing to each excerpt and its citation. Open a citation and press Escape to verify focus returns.
- **Understand.** Select **HTTP operations under /notes**. Play the trace, move the **Execution step** slider with arrow keys, and check that selection, explanation and source update together. **Open revision** should open the same indexed path in Advanced Source. Set **Explore a capability** to **Project overview** to see the logical graph. In **Advanced · files, dependency graph and search**, choose **Architecture** to test Zoom In, Zoom Out, Fit View, blank-canvas dragging and node selection. Select `notes.py` and click **View source** to see its indexed predicate. **Focus neighborhood** is available for narrowing the dependency graph.
- **Knowledge.** Open **Comprehensions** and tab through the Concept atlas. The list can scroll vertically. Labels and focus rings fit within its width.
- **Reduced motion.** In Chromium DevTools, open the Rendering panel and emulate `prefers-reduced-motion: reduce`. The automatic Play control is absent while manual steps and source synchronization remain available. Switch to `no-preference` to restore Play and the animated marker. Playback describes static indexed evidence.

Leave the application and API running after the review. The worker helper exits after each job so the queued state can be observed again.

Run the focused viewport and keyboard regression from the checkout root with `python apps/web/tests/field_guide_layout.py`. It uses the two indexed worktrees above and substitutes a long example label inside the test browser only.
