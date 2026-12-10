# V4 Batch A offline acceptance

Run from the repository root on Windows with Git, Docker, the existing backend `.venv`, installed frontend dependencies, and Python Playwright with Chromium. The fixture uses the project's PostgreSQL configuration. It creates a temporary Git repository under `test-results/v4` and a dedicated schema, which is dropped on normal shutdown. No provider calls are needed. The primary development services can keep running.

```powershell
docker compose up -d --wait db
$env:PYTHONPATH = (Resolve-Path apps/api).Path
$env:UNDERSTOOD_ALLOW_SOURCE_SHARING = 'false'
$env:UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING = 'false'
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_fixture_server.py --output test-results/v4
```

In a second PowerShell window from the repository root, build and start the production frontend against the fixture API.

```powershell
Set-Location apps/web
$env:UNDERSTOOD_API_ORIGIN = 'http://127.0.0.1:18006'
node node_modules/next/dist/bin/next build --webpack
pnpm run start --port 13019
```

In a third window from the repository root, exercise the production workspace and capture screenshots.

```powershell
python apps/web/tests/v4_teaching_smoke.py --all-pages --output test-results/v4/batch-a
```

For manual review, open `http://127.0.0.1:13019` in a fresh browser profile. Choose an explanation preference or Skip. Today explains the filter reversal and offers **Open guided lesson**. Even after Skip, the lesson opens within two actions once the project is indexed. **Settings** holds the default depth across reloads. A depth change within a lesson keeps the active step. **Investigate technically** opens the indexed capability trace, and **Advanced** exposes the dependency graph.

On step two, expand **Try a prediction**. The sample starts with `archived` set to false. **Current rule** returns it, and **Earlier rule** excludes it. Toggle the sample input and observe both outcomes reverse. **Show how we know** opens the selected source and offers the earlier revision directly. Check `notes.py` line 8. The earlier predicate is `if note['archived']` and the current predicate is `if not note['archived']`. Press Escape and check that focus returns to the invoking button. Open the same lesson from **Changes → Compare rules in a lesson** and **Knowledge → Study the filter rule**, and confirm it resumes the same step. Changes also retains the wrap toggle and historical comparison. Comparing a snapshot with itself produces no teaching artifact.

The first vertical slice was captured in `test-results/v4/vertical/`. The full run wrote `first-useful-explanation.png`, `earlier-source.png`, `technical-architecture.png` and the `today-*`, `story-*`, `changes-*` and `knowledge-*` screenshot sets to `test-results/v4/batch-a/` at 1440, 1280, 390 and 320 CSS pixels. The fixture prints its exact indexed commits and snapshot IDs at startup. Commit IDs can differ between fixture runs. The screenshots are ignored by Git and can be regenerated with the commands above.

| Batch A gate                                            | Result                                                                                                                                                                                               |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Real indexed evidence and consistent explanation depths | Passed for the Field Notes Boolean case. The test checks both revisions, the displayed rule and prediction outcomes. Manual source review confirms the explanation for the supported Boolean inputs. |
| First useful explanation and direct technical entry     | Passed for the fixture. The behavior is visible on Today, the guided flow opens within two actions after indexing, and a technical entry leads to the existing trace.                                |
| Context, navigation and accessibility                   | Passed the tested depth change, resume, keyboard step and source-dialog focus return, reduced motion, wrap toggle and layout widths.                                                                 |
| Fallback and request behavior                           | Source sharing was off. The unchanged comparison had no teaching artifact. The tested browser interactions initiated zero POST requests. No live inference or remote embeddings were used.           |
| Automated verification                                  | 188 backend and benchmark tests passed with four platform skips. Two frontend evidence tests, TypeScript, Biome, Ruff and the production build passed.                                               |

The lesson adapter currently recognizes a Python list-comprehension filter reversal that the two retained source excerpts establish. It simulates a Boolean sample and makes no claims about runtime coverage or developer intent. Unsupported subjects and missing evidence retain the existing engineering views. Depth defaults and resume are local to the browser. This review did not measure learning outcomes, repeat the independent release checks, or spend any frozen pilot requests. Batch B remains pending.
