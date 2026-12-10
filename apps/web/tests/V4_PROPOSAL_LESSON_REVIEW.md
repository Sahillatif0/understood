# V4 discovery-to-learning verification

## Observed behavior

- Every proposal offers **Teach me how it works**, **Investigate technically** and **View supporting source**. The lesson request identifies the selected proposal and pinned revision. The backend recovers its validated symbol and source references from the persisted discovery artifact. An edited or unknown proposal ID cannot select unrelated source.
- The recorded MyPortfolio result reopened as three groups. **Explore projects** contains **Follow featured project links** as a related proposed behavior. Contact and résumé navigation stay separate. Every original description, limitation and source link remains available. Grouping requires a shared topic in both titles and their cited code, plus conditional links on both sides. It organizes related reading without declaring a runtime relationship or changing the deterministic inventory.
- The compiler previously started with the function and followed indexed symbol edges. Module data had no such edge. The scoped compiler now includes small, same-file JavaScript and TypeScript constant initializers directly read by the exact selected symbol. It skips shadowed names, property-name coincidences, comments, strings and oversized declarations. It keeps graph expansion for indexed callers, callees and imports. Conditions, transformations and return expressions remain in the symbol excerpt. This change does not recursively resolve arbitrary values, aliased imports or long expressions.
- The simulated HTTP 200 streaming-error case retained the proposed behavior, source actions and sanitized diagnostic category. It displayed a concise failure message and an explicit **Retry lesson** control. The control was verified without executing a retry. No failed lesson was published. The original external provider error remains unexplained.

## Evidence check

The frozen capture and the new scoped request both refer to MyPortfolio `010aa3acbc35ac8e183b72e45b82fcfaea6d870e`. This is a comparison of the old contextual question and the new proposal action on the same feature. Both followed their respective production request paths.

| Pack                   |         Excerpts | Source characters | Relevant `ProjectIndex.tsx` ranges                                     |
| ---------------------- | ---------------: | ----------------: | ---------------------------------------------------------------------- |
| Frozen Case 2          | 6 across 6 files |             7,815 | 28–53, row rendering and conditional link                              |
| Scoped proposal replay |      2 in 1 file |             2,658 | 1–26, local project records; 28–53, row rendering and conditional link |

No frozen evidence or counters were changed. The new scoped pack dropped the unrelated About, README, specification, mascot and separate story interaction excerpts. It shows where the project data comes from and how the URL controls output. It cannot establish whether an external destination is online. These are source-length measurements for one pinned case, with no claim about provider latency, token usage or general retrieval recall.

## Chromium and regression results

At 1440 × 900 and 390 × 844, Chromium followed the recorded discovery through the actual scoped endpoint into a validated **mock** lesson. The mock analogy used an exhibition label for each project. A decision block mapped the presence of an address to displaying an open link. The technical view retained the indexed predicate and exact source ranges. Keyboard activation, depth switching, selected-step retention, mobile overflow and direct revision-correct source opening passed. Unknown proposal and wrong revision requests returned HTTP 404.

The fresh schema received one recorded discovery replay and two mocked lesson generation calls, one successful and one failed for separate proposed features. Cached discovery reported zero new requests. Reopening the saved lesson executed zero generation calls and returned the same blocks. Depth changes, step navigation and source inspection submitted zero POST requests. Local screenshots and a Chromium WebM are under `test-results/v4/real-world/proposal-lessons/`. The results document mocked teaching and application behavior, not live teaching quality or learning outcomes.

Focused results were 83 API tests passed with one PostgreSQL-dependent test skipped, five frontend unit tests passed, Ruff and focused Biome checks passed, and the production Webpack build passed with TypeScript. The browser replay used a real isolated PostgreSQL schema despite the optional unit skip. Production checkpoints are `7f0b8a3` and `b8be9ca`.

## Reproduce

From the repository root, with the local pinned Git checkout and the unchanged frozen evaluation artifacts available:

```powershell
$env:PYTHONPATH = (Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_proposal_lesson_replay.py --port 18013 --repo MyPortfolio 'E:/Coding/Github Projects/MyPortfolio' 010aa3ac
```

From `apps/web`, build with `UNDERSTOOD_API_ORIGIN=http://127.0.0.1:18013` and `node node_modules/next/dist/bin/next build --webpack`. Start `pnpm run start --port 13024`. From the root run `python -X utf8 apps/web/tests/v4_proposal_lesson_browser.py` against a fresh fixture. The replay uses the local frozen request and raw output from `test-results/v4/real-world/integrated-live/`. Its provider replacements cannot make network calls and repository sharing stays off.

Zero live inference, retries or remote embeddings were used. Both unused integrated pilot requests and all six frozen M9 requests remain reserved. Live interactive teaching and outstanding release requirements remain open.
