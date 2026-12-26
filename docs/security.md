# Security and privacy

Use Understood on a private machine with one trusted user. Keep the web app, API and database on loopback. Anyone who can access the API may be able to read indexed source. Host and browser request checks provide no user accounts or isolation between users.

Browser writes accept the configured origin hosts on ports 3000 and 8000 by default.
For a custom local frontend, explicitly add its port to the root environment file,
for example `UNDERSTOOD_ALLOWED_ORIGIN_PORTS=[3000,8000,3100]`, and restart.
Command-line clients can omit Origin. These checks do not authenticate local processes.

API responses under `/api/v1/` request `Cache-Control: no-store`. Saved lessons and
other explicitly stored browser data remain on the device. If all database connections
are in use for five seconds, a request can receive HTTP 503 with a retry interval.
The small concurrent read check in `tests/test_repository_api.py` uses a synthetic
snapshot and in-process requests. Public multi-user capacity has not been established.

## What gets indexed

- Public GitHub imports contact GitHub to resolve a branch and download a commit archive. The worker limits archive size, decompression, file counts, source size and processing time. It reads eligible files in memory without extracting archive paths to disk.
- Local imports require an approved folder. Selecting a trusted project in the desktop picker permits a local preview. Confirming import saves a directory identity under `~/.understood/folder-access` for future reads. Deleting the project removes that permission. Independently configured roots remain authorized until removed from the configuration. Working tree snapshots can include uncommitted changes. The commit inspection CLI reads committed Git objects without checking them out.
- The worker parses source as data. It does not install imported dependencies or execute repository code. File exclusions and secret detection can miss sensitive material. Inspect repositories before importing or sharing them.

## Optional AI and source sharing

The booking demo, keyword search, extractive answers and practice work without provider credentials. Open **Settings** before or after importing a project.

1. Open **Settings → Connect AI provider**. Select **Chat** for answers and lessons, or **Embeddings** for semantic search. Each role has its own saved keys, model, endpoint and sharing permission. Check the endpoint before entering a key. Changing a saved URL requires a new key.
2. For Groq chat with Google embeddings, leave Groq active in **Chat**. Under **Embeddings**, choose **Google Gemini**, enter your Google API key and select an embedding model. Use **Test connection** and **Save & activate**. Enable embedding sharing only if you approve sending search queries and source excerpts to Google. Refresh existing projects to index them with the new model.
3. **Test connection** sends a fixed sample to the selected model. It can use paid quota and sends no project code. **Active** identifies the selected profile. **Verified** records a valid reply or vector at the displayed time. It does not guarantee future availability. Checks reset on API restart. A saved key alone does not verify a connection.
4. Each local project also requires permission in Settings. Public GitHub projects use the role permissions. The booking demo stays offline. **Turn off global sharing** disables both roles. Disconnecting one independently configured role leaves the other unchanged.
5. To block sharing across profiles, set `UNDERSTOOD_ALLOW_SOURCE_SHARING=false` in the root `.env` and restart the launcher. An explicit `UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING=false` also blocks ChatGPT sharing. These settings cannot recall data already sent. Check the provider's retention policy before sharing.

## ChatGPT sign-in

Open **Settings → Connect AI provider → ChatGPT (Sign in)** and select **Sign in with ChatGPT**. Complete authorization in the default browser on the computer running Understood. Return to the dialog, test the connection, choose an available model and select **Save & activate**. Signing in leaves source-sharing settings unchanged. Disconnecting a profile leaves the separate local OAuth session in place. Remove that session from `apps/api` with `uv run --locked python -m app.intelligence.chatgpt sign-out`.

## Local storage

Provider profiles and ChatGPT sessions live in separate `providers` and `chatgpt` directories under `%LOCALAPPDATA%/Understood` on Windows or `~/.config/Understood` on POSIX systems. Windows uses DPAPI. POSIX uses owner-only file permissions. Keep these files and `.env` private.

Treat database backups, browser data and exported Markdown as source code. See [Keep your work](QUICKSTART.md#keep-your-work) for storage and recovery steps.
