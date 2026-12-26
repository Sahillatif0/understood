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

## Ask without a subscription

Use the answer selector below the question in **Ask**. The browser remembers your selection.

- **Free AI (on device)** runs Qwen2.5-Coder 1.5B on your CPU. It uses the local index and never switches to an external provider. Check the cited lines, especially for questions involving several files. A small model can misinterpret code.
- **Local search (free)** shows matching code without running a model or calling a provider. It also works while Free AI is unavailable.
- **Configured provider** uses your existing chat settings and sharing permissions. Your provider may charge for requests.

On Windows x64, install Free AI once from the project root if the model is missing.

```shell
python apps/api/app/intelligence/local_model.py
```

The installer downloads about 1.15 GB of [Qwen model weights](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF) and the [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13721) into `artifacts/local-ai` and verifies both files. Refresh Ask when the installation finishes. Subsequent questions work offline. The model loads on demand and exits after each answer. While it is busy, another question can still return local matches. These options affect Ask only. Other features retain their existing provider and sharing settings.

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
