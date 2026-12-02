# Security and privacy

Understood is a local, single-user application. Run the web and API on loopback. The API validates Host and checks Origin and Fetch Metadata on mutating requests. Repository, version, practice and progress reads use the local workspace boundary. Public hosting would require authentication, authorization and stronger worker isolation.

| Input or boundary | Handling |
| --- | --- |
| Repository URL | Accept a canonical public GitHub URL. Reconstruct requests to the GitHub API and codeload hosts. Disable redirects and ambient HTTP proxies. |
| Archive and source | Resolve a branch to an immutable commit. Bound archive size, decompression, file count, source size and elapsed time. Read regular eligible files in memory and never extract archive paths to the filesystem. |
| Trusted local import | Read committed Git objects without checkout, hooks, filters or network fallback. The operator selects the directory through the CLI. |
| Repository and user text | Parse source as data. The worker does not install repository dependencies or execute code. Practice evaluates objective responses, and submitted text has no runtime access. |
| Secrets and logs | Exclude common secret files and token signatures before indexing. Filtering is heuristic. Worker logs use identifiers and error classes instead of source text or credentials. |

Keyword search, extractive answers and practice can run without a provider. Setting `UNDERSTOOD_ALLOW_SOURCE_SHARING=true` permits selected excerpts and questions to be sent to the configured model endpoint. Model keys stay in server configuration. Remote endpoints require HTTPS. Repository-derived text is treated as evidence, and generated citations must match retrieved excerpt IDs. Provider policies govern storage and retention after data leaves the machine.
