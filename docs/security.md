# Security and privacy

Use Understood on a private machine with one trusted user. Keep the web app, API and database on loopback. Anyone who can access the API may be able to read indexed source. Host and browser request checks provide no user accounts or isolation between users.

## What gets indexed

- Public GitHub imports contact GitHub to resolve a branch and download a commit archive. The worker limits archive size, decompression, file counts, source size and processing time. It reads eligible files in memory without extracting archive paths to disk.
- Local imports require an approved folder. Selecting a trusted project in the desktop picker permits a local preview. Confirming import saves a directory identity under `~/.understood/folder-access` for future reads. Deleting the project removes that permission. Independently configured roots remain authorized until removed from the configuration. Working tree snapshots can include uncommitted changes. The commit inspection CLI reads committed Git objects without checking them out.
- The worker parses source as data. It does not install imported dependencies or execute repository code. File exclusions and secret detection can miss sensitive material. Inspect repositories before importing or sharing them.

## Optional AI and source sharing

The booking demo, keyword search, extractive answers and practice work without provider credentials. Open **Settings** before or after importing a project.

1. Check the provider and endpoint before entering credentials. A saved active profile overrides provider defaults in `.env`. A blank embedding model disables embeddings for that profile. Changing the destination of a saved API key requires entering a new key.
2. A provider test may contact the endpoint to check credentials or list models. A successful test or saved session does not establish access to live generation. Availability and charges depend on the provider and account.
3. Enable workspace source sharing only if you approve sending questions and source excerpts to the configured endpoint. Embeddings can send source during indexing. Each local repository also needs its own sharing permission, even with a local model. Public GitHub projects use the workspace permission. The booking demo stays offline from model providers.
4. To block sharing across profiles, set `UNDERSTOOD_ALLOW_SOURCE_SHARING=false` in the root `.env` and restart the launcher. An explicit `UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING=false` also blocks ChatGPT sharing. Disconnecting the active profile leaves sharing disabled. It cannot recall data already sent. Check the provider's retention policy before sharing.

## ChatGPT sign-in

Open **Settings → Connect AI provider → ChatGPT (Sign in)** and select **Sign in with ChatGPT**. Complete authorization in the default browser on the computer running Understood. Return to the dialog, test the connection, choose an available model and select **Save & activate**. Signing in leaves source-sharing settings unchanged. Disconnecting a profile leaves the separate local OAuth session in place. Remove that session from `apps/api` with `uv run --locked python -m app.intelligence.chatgpt sign-out`.

## Local storage

Provider profiles and ChatGPT sessions live in separate `providers` and `chatgpt` directories under `%LOCALAPPDATA%/Understood` on Windows or `~/.config/Understood` on POSIX systems. Windows uses DPAPI. POSIX uses owner-only file permissions. Keep these files and `.env` private.

Treat database backups, browser data and exported Markdown as source code. See [Keep your work](QUICKSTART.md#keep-your-work) for storage and recovery steps.
