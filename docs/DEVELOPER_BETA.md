# Understood developer beta

Start with the [quickstart](QUICKSTART.md) to launch the app and export a review of the booking demo. The demo uses synthetic source and runs without GitHub or a model provider.

## Review a project you maintain

1. Under **Import project**, enter a public GitHub repository URL or select an approved local repository. Wait for indexing.
2. Ask about a behavior that matters, such as how the project handles duplicates. Follow a citation to the code that implements the rule.
3. In **Changes → Tracked Rules**, record the expected behavior, a concrete example and the source lines supporting it.
4. After an edit, re-index the GitHub branch or choose **Refresh worktree**. Choose **Compare all with latest**. Use **Review newer snapshot** to inspect changed evidence and save your decision. Export important rules as Markdown.

Comparisons run on demand. An unchanged excerpt can still depend on changed code elsewhere. A partial index can miss relevant files. Verify behavior with your own tests. The beta provides no automatic test runs, PR checks, shared rule accounts or notifications.

## Approve a local Git working tree

Use a trusted repository with at least one commit. Run `git rev-parse --show-toplevel` inside it. In Understood's root `.env`, list the exact canonical root, replacing the example path.

```dotenv
UNDERSTOOD_LOCAL_REPOSITORY_ROOTS=["/home/you/projects/my-repository"]
```

Restart the launcher. Under **Local repository**, select the approved root, acknowledge local access and index it. Review uncommitted edits for sensitive data first. [Provider sharing](security.md) requires separate consent.

Native Windows disables local registration. Use a WSL2 distribution, keep Understood and the repository on its Linux filesystem, and run the launcher with Linux tools inside WSL. Enable Docker Desktop integration for that distribution if you use it. Avoid Windows-mounted paths such as `/mnt/c`.

## Troubleshooting

- **Startup fails.** Check ports 3000 and 8000. For Compose, check Docker and make sure another service hasn't taken port 5432. If the build is missing or outdated, rerun your launch command without `--skip-build`.
- **Compose rejects the database URL or login fails.** Check the shell for overrides before editing the root `.env`. Follow [database setup](QUICKSTART.md#choose-the-database) to match the local URL to the existing password. For another target, verify `UNDERSTOOD_DATABASE_URL` in the shell and use `--external-db` on every launch. Even `--skip-build` runs migrations.
- **Cannot connect.** Check <http://127.0.0.1:8000/healthz> for the API and <http://127.0.0.1:8000/readyz> for database connectivity. Check `docker compose ps db` for the default database.
- **Indexing stays queued.** Check the launcher terminal for worker errors. Restart the launcher if the worker exited. Choose **Retry indexing** for a failed job.
- **No newer snapshot.** Wait for indexing to finish. An unchanged branch or working tree may reuse a snapshot.
- **Missing or ambiguous evidence.** Inspect the newer source and pin a more distinctive range. Use **View snapshot** to revisit earlier code.
- **Rules appear missing.** Return to the original browser profile and address. Switching between `localhost` and `127.0.0.1` changes browser storage.
