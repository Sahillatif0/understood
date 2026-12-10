# V4 real-world evaluation

The evaluation started at `c836bef`. Revisions, questions and expected source behavior were frozen in `a099fb4` before opening the teaching outputs. MyPortfolio and TuraVil were new to the V4 verification set. Understood itself was new to that set and had been studied in earlier milestones. See the [frozen questions, source ranges and rubric](V4_REAL_WORLD_PILOT.md).

## Offline results

| Repository             | Intro and discovered features                                                                                                                                                         | Expected feature and implementation                                                                                                                                                                                                                                                                    | Technical access and limits                                                                                                                                                                                  |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| MyPortfolio · 34 files | The intro quotes a biographical line from README line 3. It identifies the developer but does not explain how the portfolio works. One web component, zero capabilities.              | No guided path from Home to ProjectIndex or source-backed exercise about conditional links.                                                                                                                                                                                                            | Advanced opened the actual `src/components/ProjectIndex.tsx` and displayed `PROJECTS.map`. The index labels insufficient capability evidence.                                                                |
| TuraVil · 40 files     | No project purpose was established. The index identified web and core components, zero capabilities.                                                                                  | No guided trace of the form-to-server-action inquiry or repository-specific validation/delivery experiment. The teacher displayed a labeled general request example.                                                                                                                                   | Advanced opened `src/app/contact/actions.ts` and found `submitInquiry`. The source supports conditional delivery attempts, with no evidence of a real send or inbox receipt.                                 |
| Understood · 176 files | The README intro accurately describes the product. Five components and 13 route-based capabilities were found, including import. Health and readiness routes also appear in the list. | The import trace collects the API, enqueue and claim logic, worker and preparation/cache ranges. It supplies a specific static journey with a labeled inferred handoff. Most implementation stops have file links and limited beginner explanation. No import-specific interactive lesson was offered. | The technical trace and linked source were accessible. The 320 px trace keeps readable nodes inside a scroll region. The excerpts do not establish a complete run or final publication for a particular job. |

The named workflows produced one usable static cross-file journey and no source-established interactive experiences across the three projects. The remaining subjects have source navigation and explicit limits. The existing capability fallback recognizes explicit routes and supported Python exports. It did not turn the Next.js route entry points, page composition or server action into capabilities. The evidence supports that discovery gap. These three cases do not establish a population-wide failure rate.

## Browser and regression evidence

The full Batch C smoke passed again in Chromium at the starting implementation, with all three teaching scales and depths, historical source, TypeScript request/normalizer journey, recommendation pause and resume, source inspection, keyboard interaction, reduced motion, and desktop/mobile layout. Two same-file route-binding regressions passed separately. This is implementation verification by the implementation agent. The recorded independent CONDITIONAL PASS still stands.

The production build and a second browser recording exercised the three real-world repositories. The browser used zero POST requests for the deterministic overview, teacher and technical inspection interactions. Five frontend unit tests passed. The targeted addition correction introduces a concrete two-pile example and a whole-number experiment before showing the technical reduction details. It applies to supported addition-shaped source, including Workshop Ledger. The experiment gives an illustrative result with no repository execution or network request.

Artifacts are under `test-results/v4/real-world/`. `batch-c/` contains the repeated acceptance flow and motion. `browser/` contains the three-repository capture, including source fallback and a mobile trace. `ledger-intuition-390.png` and `ledger-intuition.webm` capture the corrected lesson on the same indexed Workshop Ledger fixture. `indexed.json` records the offline inventory and trace evidence. `question-preflight.json` records the six provider-disabled endpoint results.

## Live preflight disposition

All six offline question responses were extractive and marked unverified. These are the displayed fallback citations, not the complete provider input.

- Case 1 surfaced Home and neighboring sections but did not display the ProjectIndex implementation range. Treat the conditional-link detail as missing unless the exact outbound pack contains it.
- Case 2 displayed the action and calling form. Case 5 displayed the configuration guard and outbound request in one source range.
- Cases 3 and 4 displayed API initiation, enqueue and claim excerpts. The displayed fallback did not include the worker implementation; forbid claims beyond the reviewed pack.
- Case 6 displayed the outbound action and unrelated context. An extractive result does not show that the model can abstain. The source cannot confirm an inbox delivery.

Actual usage was **zero live inference requests and zero remote embedding requests**. Before sending anything, require separate approval for the exact three pinned revisions and reviewed excerpts, the configured ChatGPT Responses adapter with `gpt-6.1-terra`, and **at most six new physical requests with zero retries and zero remote embeddings**. Keep source sharing off until approval. Confirm the embedding provider is disabled in the isolated pilot process and freeze the outbound evidence by offline request capture. The six original frozen Milestone 9 requests remain reserved.

## Reproduce

Use the existing PostgreSQL, Python, Node and Chromium prerequisites from the Batch C runbook. The runner uses a dedicated PostgreSQL schema and reads committed Git blobs. It does not check out, modify or execute the assessed repositories.

```powershell
$env:PYTHONPATH = (Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_real_world.py --repo MyPortfolio 'E:/Coding/Github Projects/MyPortfolio' 010aa3ac --repo TuraVil 'E:/Coding/Github Projects/turavil' 6e797542 --repo Understood 'E:/Coding/Github Projects/understood' c836bef
```

In another window, set `UNDERSTOOD_API_ORIGIN=http://127.0.0.1:18010`, build with `node node_modules/next/dist/bin/next build --webpack` from `apps/web`, and run `pnpm run start --port 13022`. Then run from the repository root.

```powershell
python apps/web/tests/v4_real_world_browser.py --output test-results/v4/real-world/browser
```

Independent acceptance, broader teaching generalization, human learning outcomes, live model teaching quality and the existing M8/M9 release gates remain open.
