# Understood developer beta

Start with the [quickstart](QUICKSTART.md) to launch the app and export a review of the booking demo. The demo uses synthetic source and runs without GitHub or a model provider.

## Review a project you maintain

1. Under **Import project**, enter a public GitHub repository URL or choose **Browse folders**. Wait for indexing.
2. Ask about a behavior that matters, such as how the project handles duplicates. Follow a citation to the code that implements the rule.
3. In **Changes → Tracked Rules**, record the expected behavior, a concrete example and the source lines supporting it.
4. After an edit, re-index the GitHub branch or choose **Refresh worktree**. Choose **Compare all with latest**. Use **Review newer snapshot** to inspect changed evidence and save your decision. Export important rules as Markdown.

Comparisons run on demand. An unchanged excerpt can still depend on changed code elsewhere. A partial index can miss relevant files. Verify behavior with your own tests. The beta provides no automatic test runs, PR checks, shared rule accounts or notifications.

## Import a local project

1. Choose **Browse folders** on the computer running Understood. Select a trusted project folder, or the top-level folder of a Git working tree. Windows users can select a local drive directly. Git projects can include uncommitted edits and new files.
2. Expand **Ready to index** and **Excluded**. Review sensitive files before continuing. Excluded directories appear as a single entry and Git can omit ignored paths entirely. Detection can miss secrets.
3. Confirm folder access and choose **Import project** within ten minutes. The worker reads the folder again when indexing starts, so changes made after preview can be included. [External sharing](security.md) requires separate consent.
4. Open **Latest revision** to refresh manually or enable **Auto-refresh**. While this project is visible, Understood checks every 30 seconds and queues indexing only if the snapshot changed. Switching projects or reloading turns automatic checks off.

The picker needs a graphical session and Python Tk on the API computer. For a headless setup, list exact approved folders in the root `.env`, restart the launcher and select one under **Approved folders**.

```dotenv
UNDERSTOOD_LOCAL_REPOSITORY_ROOTS=["/home/you/projects/my-repository"]
```

## Troubleshooting

- **Hosted free tier reached a limit.** Ask shows a retry time when the provider
  returns HTTP 429. Within one API process, requests to that model, endpoint and
  credential pause for 1 to 3,600 seconds, defaulting to 60 seconds. Restarting the
  process clears the pause but cannot reset provider quotas. Cached answers and
  local source matches remain available. **Use local search for now** changes the
  current selector without resending a question or overwriting the saved preference.

- **Startup fails.** Check ports 3000 and 8000. For Compose, check Docker and make sure another service hasn't taken port 5432. If the build is missing or outdated, rerun your launch command without `--skip-build`.
- **Compose rejects the database URL or login fails.** Check the shell for overrides before editing the root `.env`. Follow [database setup](QUICKSTART.md#choose-the-database) to match the local URL to the existing password. For another target, verify `UNDERSTOOD_DATABASE_URL` in the shell and use `--external-db` on every launch. Even `--skip-build` runs migrations.
- **Cannot connect.** Check <http://127.0.0.1:8000/healthz> for the API and <http://127.0.0.1:8000/readyz> for database connectivity. Check `docker compose ps db` for the default database.
- **Indexing stays queued.** Check the launcher terminal for worker errors. Restart the launcher if the worker exited. Choose **Retry indexing** for a failed job.
- **No newer snapshot.** Wait for indexing to finish. An unchanged branch or working tree may reuse a snapshot.
- **Missing or ambiguous evidence.** Inspect the newer source and pin a more distinctive range. Use **View snapshot** to revisit earlier code.
- **Rules appear missing.** Return to the original browser profile and address. Switching between `localhost` and `127.0.0.1` changes browser storage.
