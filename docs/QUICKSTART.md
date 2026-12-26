# Understood local beta

Run Understood on a private computer for one user. The booking demo needs no account, API key or paid service. Keep the app on loopback.

## Start from the ZIP

1. Extract the entire ZIP to a writable folder. Open a terminal in the folder containing `launch.py`.
2. Install Python 3.12–3.14, uv, Node.js 22 or later with npm, and Docker with Compose. Start Docker. You need internet access to install dependencies and download the database image. Install Git to import Git working trees. Plain folders work without Git.
3. Run the launcher and leave the terminal open. Use `python3` in place of `python` if needed.

```shell
python launch.py
```

Wait for startup, then open <http://127.0.0.1:3000>. The API uses `127.0.0.1:8000` and PostgreSQL uses `127.0.0.1:5432`. No configuration file is required for the defaults.

## Ask with hosted free models

In **Settings → Connect AI provider → Chat**, choose one provider, paste its API key, test the connection and activate it.

- For **Groq**, use a [Free Plan](https://console.groq.com/docs/rate-limits) account and a suggested chat model. A paid Groq account may incur charges for the same model ID.
- For **OpenRouter**, select [`openrouter/free`](https://openrouter.ai/openrouter/free) or a specific model ID ending in `:free`. The free router can choose a different model for each request.

Enable sharing only for code you want to send to that provider. Local projects also need project permission. **Hosted free tier** uses the active chat provider and the local search index. It needs no embedding key. If the provider reaches its limit, Ask shows source matches without switching to a paid model. **Configured AI** lets you use other models and may incur charges. **Local search** sends no model requests.

## Practice an answer

1. Open **Ask**, pick a suggested question and press **Ask**. Check the preferred file above the suggestions. Editing the question clears its automatic preference.
2. Open a cited line. When the answer includes a call trace, inspect both ends. Inferred calls may resolve differently at runtime.
3. Choose **Practice this answer**. Write your prediction and open **Check my explanation**. The note and checklist stay in the open exercise. Neither affects your grade.
4. Select an answer and submit. If the grade cannot be confirmed, use **Retry submission** in that exercise. The app reuses the attempt ID. Inspect the assessed lines to understand the feedback. Some excerpts only support a self-check.
5. Visit **Learn** for a suggested next step. Repeating a question after an unassisted pass and a gap of at least 24 hours can contribute to delayed recall. Mastery requires multiple distinct exercises.

**Saved Lessons** keeps the original evidence in this browser. After a refresh, expand **Review saved evidence** to compare changed lines. A missing path may have been renamed. Understood does not automatically associate it with another file.

For semantic search, open **Settings → Check semantic search**. **Resume embeddings** asks for confirmation before sending up to 16 missing sections to the selected embedding provider. Repeat only if you want to use more quota. This is optional for Ask.

## Review a booking change

1. Choose **Open booking rules demo**. In an existing workspace, look under **Import project**.
2. In **Ask**, try a suggested question. Open a citation and read the source. Try a question in **Learn → Practice**.
3. Choose **Review sample rules**, **Load sample rules**, then **Index sample update**. Wait for indexing and choose **Compare all with latest**.
4. The booking cutoff needs review. Open **Show comparison evidence** if collapsed. The cutoff changed from 60 to 30 minutes. The party-size excerpt moved to lines 9–11 without changing.
5. On the cutoff rule, choose **Review newer snapshot** and select **Behavior change confirmed**. Enter “Book at least 30 minutes ahead” and “A request 45 minutes ahead is accepted.” Set the range to lines 3–7, choose **Preview evidence**, check the source and confirm it. Choose **Save reviewed revision**.
6. Choose **Export Markdown** on that rule. Open the download and check both revisions and their source excerpts. Keep the file private.

## Stop and restart

Press Ctrl+C in the launcher terminal to stop the app. The database stays available. To stop it while retaining its data, run `docker compose stop db` from the same folder. After a successful build, use `python launch.py --skip-build` for repeat starts. Run the full command after an update.

## Choose the database

**Default Compose database.** Leave both database variables unset for the defaults. For a custom password on a new volume, use the first two database settings in `.env.example` as a template for the root `.env`. Set `POSTGRES_PASSWORD` to the raw password and `UNDERSTOOD_DATABASE_URL` to `postgresql+psycopg://understood:PASSWORD@127.0.0.1:5432/understood`. Replace `PASSWORD` with the URL-encoded password. Only the password may vary. Query parameters and fragments are rejected. Shell values override the file. Changing `POSTGRES_PASSWORD` does not reset an existing volume's database password.

**Any other database.** Back up a dedicated PostgreSQL database with pgvector available. Set `UNDERSTOOD_DATABASE_URL` in the launcher's shell to its `postgresql+psycopg://` URL and run `python launch.py --external-db` to bypass Compose. A root `.env` alone cannot select this mode. On every restart, verify the shell URL and keep `--external-db`, including with `python launch.py --external-db --skip-build`. Both modes run migrations even when reusing a build.

## Keep your work

- PostgreSQL stores indexed source, snapshots and learning progress in the default Docker volume. Keep the same project folder and avoid deleting volumes. Before upgrading, stop the app and leave the database running. With the default Compose setup, run these commands from the extracted root using a fresh backup filename.

```shell
docker compose exec -T db pg_dump -U understood -Fc -f /tmp/understood.dump understood
docker compose cp db:/tmp/understood.dump ./understood.dump
```

- Move the dump to private storage outside the installation. To recover, use PostgreSQL's `pg_restore` with the dump and an empty database, then point `--external-db` at that database through `UNDERSTOOD_DATABASE_URL`.
- Rules and saved lessons live in this browser profile at this address. Keep the same profile and URL. Export important reviews before clearing site data. Markdown is for reading only. A database restore cannot recover browser data.
- Protect your `.env` and local provider credentials separately. Open **Settings** even before importing a project. Leave sharing off to keep source away from providers. Local projects also require individual permission. See [Security and privacy](security.md) before connecting a provider.

## Next steps

Import a public GitHub repository or choose **Browse folders** to preview a local project. The desktop picker uses Python Tk and works with plain folders and Git projects. See the [beta guide](DEVELOPER_BETA.md) for setup, troubleshooting and comparison limits.
