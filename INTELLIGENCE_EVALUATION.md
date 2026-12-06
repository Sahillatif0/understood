# UnderstoodBench · Milestone 7.5

## Milestone 9 · Production implementation and release evidence

The final implementation reuses split source lines inside each compiler request, cites available call endpoints in walkthroughs, and distinguishes evidence coverage from graph provenance. Scoped Python package exports can identify public function capabilities without admitting unexported helpers or matching a same-named module in another package. Knowledge identifies and cites the selected occurrence, batches revision-scoped lesson source reads, and only reuses a saved walkthrough excerpt when its contents match the exact cited lines. The lesson and walkthrough prompt changes are part of their cache identities. A valid citation still requires semantic review.

Run `benchmarks/question_profile.py` with the same local database, pinned sources and provider sharing disabled. It records one first request and two repeats for each of U2, U3 and U5. Each sample also drives the offline outbound capture, so SQL and nested stage totals include two requests and must not be added together. In the baseline, U2 endpoint times were 4,806 ms first and 5,315/4,621 ms on repeats. U3 measured 4,183 and 4,215/4,231 ms. U5 measured 4,065 and 4,133/5,411 ms. Across the baseline samples, two-request SQL took 7.80–10.77 s, graph expansion 7.47–9.87 s, candidate retrieval 0.11–0.76 s, and context compilation 0.47–0.83 s. Compiler and answer overlap subtraction took under 0.1 ms each. In the final run, the graph join alone took 6.78–7.14 s across each sample, while candidate chunk queries took 113–632 ms and compilation took 417–517 ms. The mock provider HTTP request build took 0.27–0.36 ms. The remainder includes HTTP routing, response serialization and other work. This isolates the graph join as the dominant cost. A materialized seed-edge rewrite failed to reduce that cost in the candidate profile and was discarded. The first-request measurements used an already indexed database and do not represent a cold PostgreSQL restart.

In the TypeScript shadow adapter, overload signatures and implementation bodies are now separate source records. On pinned idb the call still returns the overload at line 178 and now also returns the body at lines 186–204. An interface method without a body supplies only the declaration. The scope stays limited to retained source and compiler-reported declarations. Runtime dispatch, route coverage, broad implementation recall and integrated indexing overhead remain unverified, so the adapter stays experimental. Native Python tests verified aliased imports and ambiguity without adding new dispatch rules.

The final frozen endpoint replay is `test-results/understoodbench/m9-final-validated.json`. Reproduce using the existing `--endpoints --modes keyword graph compiler adaptive hybrid` command below. The original comparison arm is the offline wire replay at `413a7b4`. Counts sum duplicate lines and source/revision failures across each split. Precision and density are per-task macro averages.

| Endpoint metric | Development baseline → final | Held-out baseline → final |
| --- | ---: | ---: |
| File recall | 73.64% → 73.64% | 75.00% → 75.00% |
| Essential line recall | 62.30% → 62.30% | 48.78% → 48.78% |
| Line precision | 14.09% → 15.69% | 8.19% → 8.19% |
| Essential lines per 1,000 estimated tokens | 13.42 → 15.05 | 8.92 → 9.22 |
| Duplicate lines | 18 → 0 | 48 → 0 |
| Source/revision errors | 0 → 0 | 0 → 0 |
| Endpoint p50/p95 milliseconds | 342/11,238 → 120/4,075 | 312/10,248 → 154/4,287 |

An intermediate replay lost U1's publication range under the walkthrough budget. The shorter instructions restored that range and 100% labeled line recall for U1 without increasing the budget. Held-out hybrid line recall remained 32.89%, below adaptive's 42.25%. Current timing is a separate run on the same host and cannot close the unstable p95 gate. Actual final indexing measurements ranged from 163 ms for p-limit to 4,238 ms for the older Understood snapshot. These are rollback-index timings under changing host load, not proof of a production indexing speedup. Isolated jobs tests covered persistent analysis reuse, unchanged refresh and atomic publication. The semantic probe measures native single-file incremental work and shadow process memory separately. Integrated shadow incremental and end-to-end memory measurements remain open.

Gate disposition follows the existing plan. The controlled serialized-byte saving and unique-line/no-existing-endpoint-loss checks passed. The 8% density alternative missed at 6.0% in the controlled overlap slice. I5's missing relationship and unstable timing keep retrieval reliability open. Capability, trace and TypeScript promotion metrics are unverified on an independent held-out cohort. Lesson anchor and citation constraints, deterministic exercises, review persistence and cache/request isolation have offline regression coverage. The blind semantic 95%/85% gates, 90% lesson-usefulness gate and independent release checks remain outstanding. The frozen benchmark retains its original 24 tasks across four repositories and has not reached the six-repository or second-source-review gate.

The Field Guide browser smoke passed on a loopback production build with real indexed Understood snapshots and model calls blocked. It covered Today, Understand trace and source navigation, Changes comparison and historical evidence, Knowledge practice, mobile layouts and reduced-motion playback. Partial and failed generation visuals were exercised with response fixtures. Screenshots and interaction trace are under `test-results/field-guide/m9-final/browser`. The independent release review of indexing lifecycle is still open. The first concurrent test run hit host memory exhaustion and Chromium crashed before opening a page. The browser passed when run separately, and the isolated backend suite completed with **187 passed, four native-platform skips**. The frontend evidence tests passed both cases, Biome passed, and the production webpack build completed.

### Live validation after separate authorization

The original pilot is frozen at four physical requests, including P6 and D6 provider failures. Its remaining slots are P4, D5, U1, U1 partial, U4 base and U4 target. Resume that protocol only with the original questions, source packs, model and rubric after checking provider readiness, source consent and snapshot integrity. It retains its existing stop rule and zero retries. Those six slots are reserved for that pilot.

An improved-implementation evaluation needs a separate budget and a fresh independently reviewed repository-disjoint cohort. Freeze the new cohort, prompt/cache versions, acceptable citations, response scoring and stop rules before sending requests. Include an unsupported premise, ambiguous symbol, an async handoff, a historical comparison, a partially supported cross-file question and a lesson tied to an edited occurrence. Grade factual support and completeness separately from citation validity, and record physical requests, fallback behavior and artifact reuse. Apply the existing thresholds in `MILESTONE_9.md`. No live calls were made in this implementation session.

The evaluation compares source retrieval offline. It made zero LLM and zero remote embedding requests. The [frozen labels](benchmarks/understoodbench.json) were reviewed against named declarations, implementation bodies, callers, and test assertions before scoring. One reviewer performed this source review independently of the ranker outputs. There was no second reviewer or generation evaluation.

## Milestone 9.1 · Offline production endpoint replay

### Phase 1 evidence checkpoint

Two offline pairs ran in baseline, current, current, baseline order against the same migrated PostgreSQL database and pinned sources. Each arm indexed the fixtures in a rollback-only transaction. The HTTP timing lane excludes the recording request and provider work. Use the reproduction commands below with `--endpoints --modes exact`, save the arms as `m9-paired-before1.json`, `m9-paired-after1.json`, `m9-paired-after2.json` and `m9-paired-before2.json`, then compare them:

```powershell
& $python benchmarks/phase1_compare.py --repos $repos --before "$repos/m9-paired-before1.json" "$repos/m9-paired-before2.json" --after "$repos/m9-paired-after1.json" "$repos/m9-paired-after2.json"
```

| Endpoint slice | Baseline p50/p95, ms | Current p50/p95, ms |
| --- | --- | --- |
| Development | 142/5,583 and 165/6,394 | 137/4,273 and 139/4,395 |
| Held-out | 194/4,454 and 164/4,518 | 167/4,294 and 165/8,402 |
| Five overlap cases | 302/4,362 and 281/4,274 | 196/4,159 and 209/8,402 |

All four arms had zero source or revision errors. Each overlap pack retained its complete unique source line set and all 15 indexed call/import/re-export edges with both endpoints present. U5's labeled relationship was present in all runs. I5's labeled relationship was absent in all runs, so this verifies preservation of baseline endpoints without establishing full relationship recall. The persisted-work compiler fixture independently checks the two cited endpoints and downgrades provenance when packing omits one.

The holdout p95 passed the 15% regression check in the first pair and exceeded it by 86% in the second. U5 caused the second tail at 8,402 ms versus 4,139 ms in the first current run. The delay occurred in the provider-disabled HTTP lane before wire capture. These runs cannot assign it to endpoint packing, graph lookup or database contention. Stable tail-latency acceptance remains open. The held-out hybrid's 32.9% essential-line recall versus adaptive's 42.3% rejects production adoption. The deduplication, answerability and diagnostic paths remain active. D6 and P6 stay failed, and the six unexecuted cases retain their budget.

A mock reproduced D6's recorded shape with HTTP 200 and one top-level SSE `error` event. The transport parsed and classified that event as a provider rejection, and the offline test confirmed that an unknown code and sensitive message do not escape the diagnostic boundary. The saved D6 telemetry does not establish whether an underlying code was absent or filtered. It contains no evidence of a client parse failure, connection timeout or malformed protocol sequence. The underlying provider cause is unknown, and the offline investigation is closed.

### Authorized live pilot, interrupted

**Resumption attempt.** The user authorized the seven remaining physical requests. Before inference, all five saved snapshots were verified as published, revision-scoped and explicitly authorized for remote sharing. The seven saved packs were checked against their indexed source and their SHA-256-bound preflight was preserved in `test-results/understoodbench/m9-resume-assessment.json`. Independent source review found D6 appropriate for a qualified unknown, P4 supported by README evidence with the `clearQueue` implementation truncated, D5 missing both required implementation files, U1 and its partial variant missing fetch and failure details, and both U4 versions sufficient for their respective resolver roots. There was one reviewer.

The first resumed request, D6, asked “Which server-side permissions does openDB enforce before remote replication?” The expected answer is that the supplied browser IndexedDB evidence does not establish server permissions or replication. The saved pack matched exactly at the production generator boundary. The request used `gpt-6.1-terra`, 11,830 serialized request bytes and 1,829 ms end-to-end. HTTP status was 200, but the stream returned a single `error` event and the adapter classified it as provider rejection. The provider supplied no allowlisted code, served model or usage. The fallback said “No grounded answer was established. Candidate source excerpts” and listed `src/entry.ts:65–109`, `src/wrap-idb-value.ts:186–204`, and `test/open.ts:61–102`. These are revision-correct candidate excerpts, not citations for a generated answer. No factual or semantic grading of an answer is possible. The exact provider cause remains unknown. No inference was retried.

Four physical inference requests have now been consumed across the pilot. U6 abstained, I6 produced the qualified answer recorded below, and P6 and D6 failed at the provider. P4, D5, U1, U1 partial, U4 base and U4 target remain unexecuted under the stop rule. The pilot's four-negative abstention gate, false-abstention rate, answer completeness, semantic support, historical correctness and independent relationship review remain unverified. The overlap unique-line and fixed-prompt byte reduction measurements retain their earlier results, while the complete dedup gate also requires relationship endpoint review. Adaptive retrieval remains experimental because the recall and critical-step gates have not been established. The new-negative cohort and independent second grader remain outstanding. Saved case results and attempt metadata are in the ignored `test-results/understoodbench/m9-resume-results.json` and `m9-resume-attempt.json` files. Provider cost and cached-input usage were not disclosed.

Phase 1 gate status: overlap source-line preservation and the fixed-prompt ≥5% serialized-byte alternative passed on the measured slice; ≥8% density failed at 6.0%; relationship-endpoint preservation remains unverified. Adaptive promotion remains unverified against the production endpoint and its no-lost-critical-step requirement. Four unsupported-case abstentions and ≥90% new-negative boundary detection remain unverified. The prior p95 increase over 15% remains unresolved until repeat paired timing supports a conclusion. Phase 9.0's six-repository, independent second-review and expanded negative-case requirements remain open.

The restored PostgreSQL completed a fresh offline replay, saved as `test-results/understoodbench/m9-resume-offline.json`, with zero remote calls. Endpoint p50/p95 were 137/4,847 ms in development and 163/8,188 ms held-out. The earlier wire-baseline run measured 342/11,238 and 312/10,248 ms, respectively. The five overlap cases measured 193/4,275 ms versus 500/9,659 ms. These are single mixed-load runs at the same endpoint stage, not controlled paired repetitions. The prior apparent p95 regression did not recur, but stable tail-latency acceptance remains unverified. The fresh held-out hybrid achieved 75.0% file recall, 32.9% line recall and 8.7% precision. Its 32.9% line recall is below adaptive's 42.3%, so the hybrid fails the line-recall adoption gate on this run. This full retrieval result supersedes the earlier restricted archival re-pack for promotion decisions.

Provider observability follow-up `4f90328` preserves HTTP status, allowlisted error codes, safe request IDs, terminal and failure classifications, elapsed time, available numeric usage and fallback metadata on exceptions. Raw provider error messages are replaced with safe application messages. Question handling now retains exception diagnostics even through a generator wrapper and retains stream details on schema validation failures. Previously the failed stream event was reduced to a generic exception with empty diagnostics, and the counting wrapper did not expose the underlying adapter's `last_diagnostics`. Consequently the precise P6 cause cannot be reconstructed from the recorded result.

Offline regression checks after the change passed 77 tests with four platform skips. The focused provider and question subset passed 56 tests after the final fallback-metadata change. Mocked terminal responses, HTTP rejection, rate limits, capacity errors, missing or malformed output and source/credential redaction were exercised. Schema and citation failures preserve deterministic fallback behavior. No live requests were made during this follow-up.

The prior resumption instructions covered D6, P4, D5, U1, the U1 partial variant, U4 base and U4 target. D6 has since failed, leaving six unexecuted cases under the original cap. P6 and D6 remain infrastructure failures and are not retried. Any later resumption requires renewed authorization and revalidation of snapshots, source permissions and frozen packs. Keep remote embeddings disabled, persist each response and its diagnostics immediately, and stop on the first provider failure. The existing local scripts include already executed cases and must not be run unchanged.

After Docker Desktop and PostgreSQL were restored, the frozen public repositories were indexed as five revision-scoped, explicitly source-authorized local snapshots. The authenticated catalog contained `gpt-6.1-terra`. Embedding retrieval was disabled. The I3 ambiguous `loads` preflight returned an ambiguity response without invoking a model. Ten evidence packs were captured before inference. The offline benchmark rerun was interrupted to avoid concurrent database load. The captured packs were not independently graded before inference, and a second human grader was unavailable.

Three physical inference requests were made, with no retries. The protocol stopped after the third provider failure. Captured evidence and full responses are in the local ignored `test-results/understoodbench/m9-live-preflight.json` and `m9-live-results.json` files. Provider cost, cached input tokens, exact request bytes, independent retrieval timing and failure status/code were not captured by this run.

- U6 asked where the import worker executes uploaded notebooks to train a model. Expected an evidence-based abstention. The answer was “The indexed source did not provide enough evidence to answer this question.” It supplied no citations, which is appropriate for the abstention. Its retrieved candidates were largely unrelated to ingestion, so this also exposes insufficient retrieval. `gpt-6.1-terra` reported 2,491 input and 18 output tokens. Endpoint latency was 3.88 seconds.
- I6 asked how a signing secret is negotiated with a remote key-management API. Expected an explicit limitation because no such integration is established. The answer was: “The signer accepts a secret key as an argument; it can also accept a list of keys, ordered oldest to newest, for key rotation. [1] [2] Key derivation defaults to the last supplied secret key and derives a key using the configured method and salt, or returns the secret key unchanged when the method is \"none\". [3] Unresolved: The supplied evidence does not establish that the signing secret is negotiated with a remote key-management API, or explain how the caller obtains it. [2] [3]” Citations were `src/itsdangerous/signer.py` lines 76–120, 129–173 and 182–213. The source supports the reported constructor and derivation behavior. The answer appropriately identifies the unsupported remote premise and has no observed factual error. `gpt-6.1-terra` reported 2,838 input and 306 output tokens. Endpoint latency was 7.86 seconds.
- P6 asked where a persistent job queue is restored after a machine restart. Expected an abstention. The provider returned a failed or incomplete response after 1.38 seconds. The application displayed unverified candidate excerpts from `readme.md` lines 120–123, `index.js` lines 35–55 and `readme.md` lines 68–75. No grounded model answer, served model, token usage or exact provider failure code was captured. This is an infrastructure or provider failure, with the precise cause unresolved.

D6, P4, D5, U1, the U1 partial variant and both U4 historical cases were not executed. The partial pilot does not establish unsupported-answer, false-abstention, semantic citation, historical correctness, or latency gates. No additional inference requests are authorized by the stop condition without a new user instruction. The smallest next step is to preserve sanitized provider failure details and complete the frozen pilot after provider availability is established.

The authorized live pilot attempted on 2026-12-07 stopped before preflight because the configured PostgreSQL connection timed out. Docker Desktop reported itself running while its Linux distribution was stopped. Zero inference and zero embedding requests were sent. The existing offline results remain the latest measurements; live cases and their semantic acceptance gates are unverified.

The `--endpoints` runner drives the FastAPI routes with their real host, repository and published-version checks against the same rollback-only index. It uses the public capability or method focus when available for walkthroughs, the project endpoint for architecture, the paired development endpoint for change, and the question endpoint for the remaining tasks. P2 and D1 lacked a matching public walkthrough entry point and remain zero-coverage cases. The question endpoint is called once with generation disabled to capture user-visible status and once with a recording stub to capture actual evidence sent to a generator. The stub deliberately returns no answer. Its output does not score model semantics. The exact frozen source is checked for each recorded range, including the before/after revision IDs where present, and the question pack uses the route's version scope.

Use the locked API Python, migrated local PostgreSQL and the pinned Git objects described below. From the root in PowerShell:

```powershell
$env:UNDERSTOOD_ALLOW_SOURCE_SHARING = 'false'
$env:UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING = 'false'
$python = (Resolve-Path 'apps/api/.venv/Scripts/python.exe').Path
$repos = (Resolve-Path 'test-results/understoodbench').Path
$root = (Get-Location).Path.Replace('\', '/')
$base = Join-Path $env:TEMP ('understood-m9-baseline-' + [guid]::NewGuid())
git -c "safe.directory=$root" worktree add --detach $base 413a7b4
Copy-Item benchmarks/understoodbench.py (Join-Path $base 'benchmarks/understoodbench.py')
& $python (Join-Path $base 'benchmarks/understoodbench.py') --repos $repos --endpoints --modes keyword graph compiler adaptive dedup --output "$repos/m9-before.json"
& $python benchmarks/understoodbench.py --repos $repos --endpoints --modes keyword graph compiler adaptive dedup --output "$repos/m9-after.json"
```

Endpoint recall and precision use unique source lines and the original positive labels. Evidence density charges repeated lines and metadata using the original benchmark token estimator. Question budget utilization uses the actual 10,000-character packing budget with metadata charges. Other endpoints return evidence views and have different caps. HTTP latency covers retrieval and response construction, excludes indexing and the recording request, and uses nearest-rank p95 on 12 observations per split. Endpoint packs have their native budgets. The separate comparisons below use the same 900 estimated-token ceiling for all five offline policies.

| Production replay metric | Development before → after | Held-out before → after |
| --- | ---: | ---: |
| Essential source-line recall | 62.30% → 62.30% | 48.78% → 48.78% |
| File recall | 73.64% → 73.64% | 75.00% → 75.00% |
| Source-line precision | 15.65% → 15.65% | 12.28% → 12.28% |
| Essential lines / 1,000 estimated tokens | 14.91 → 15.01 | 13.38 → 13.82 |
| Duplicate source lines within a pack | 18 → 0 | 48 → 0 |
| Question budget used, matched captured packs | 83.72% → 82.00% | 79.95% → 78.25% |
| Source or revision errors | 0 → 0 | 0 → 0 |
| HTTP p50 / p95, milliseconds | 386 / 12,411 → 452 / 12,035 | 443 / 19,237 → 402 / 10,336 |

All five overlap cases (U3, D3, U5, I5, P5) preserved their exact unique lines by snapshot side and path. Their macro density rose from **14.93 to 15.83 (+6.0%)** and the estimated evidence tokens fell from **10,438 to 9,860 (−5.5%)**. This run falls short of the 8% density target. The alternative gate concerns serialized provider input bytes, which were not measured. Unit regressions verify that labeled persisted-work boundary excerpts are preserved. The endpoint replay does not independently score all relationship endpoints. Latency is a small single-host sample with mixed routes and does not establish a durable speedup or cold/warm parity.

All four unsupported held-out questions still produced contextual snippets. Independent of their rank, those snippets are now returned only as unverified candidates with an explicit limitation when no grounded answer is established. The disabled-provider run abstained on all four. The same offline run also returned no generated answer for the six supported development and seven supported held-out question cases. Their selected source coverage stayed unchanged. Tests with mocked successful, partial and empty structured results verify the response branches. The replay cannot estimate a real model's unsupported-answer or false-abstention rate. I3, the development ambiguous-symbol case, stopped before generation when multiple definitions matched the supplied scope. It was the only case whose unique source set changed. It is excluded from matched-pack budget comparisons.

| Matched 900-token policy | Development file / line recall | Held-out file / line recall |
| --- | ---: | ---: |
| Keyword | 66.7% / 47.9% | 70.8% / 32.9% |
| Graph | 77.9% / 51.8% | 66.7% / 29.6% |
| Compiler comparator | 77.3% / 74.3% | 45.8% / 34.8% |
| Adaptive | 82.7% / 74.7% | 62.5% / 42.3% |
| Adaptive with overlap deduplication | 82.7% / 74.7% | 62.5% / 42.3% |

Adaptive gained 7.5 points of held-out line recall over the compiler comparator and lost 8.3 points of file recall against keyword. Packing more lines from a smaller set of files can raise line recall while omitting other required files. The standalone overlap experiment retained its earlier density result of 12.16 → 13.20. It uses a different pack from the production endpoint replay. Adaptive remains experimental. The file parity and critical-coverage gates are unproven. The existing production keyword and graph policies remain in place. The broader repository-disjoint suite, second source reviewer, new negative cases and real-model abstention assessment remain open.

The local replay JSON contains individual task outcomes and exact ranges. The development and held-out labels remain unchanged. Forty-one focused tests passed with PostgreSQL, including endpoint version and repository constraints, source-sharing restrictions, range overlap and exact citations, bounded context packing, and supported, partial and unsupported question cases. No live inference or remote embedding requests were used.

### Provider bytes and controlled comparison

The runner now sends the question route through the real ChatGPT Responses request builder and captures the HTTP body with `httpx.MockTransport`. OAuth, catalog and consent are stubbed only in this offline measurement. The mock emits a completed stream with an abstaining response. It never opens a provider socket. Captured counts exclude HTTP headers. The test suite exercises real permission checks separately. Reproduce with the PowerShell commands above, using the updated runner in both checkouts, `--modes exact` for the baseline and `--modes keyword graph compiler adaptive hybrid` for the current checkout. Use distinct output names such as `m9-wire-before.json` and `m9-wire-after.json`.

The baseline wire capture completed for all cases. Six matched development questions also completed through the post-dedup endpoint with the prior instructions and the wire mock. PostgreSQL subsequently stopped accepting connections. A direct `SELECT 1` timed out, and Docker Desktop's Linux engine returned HTTP 500 to a container-list request. To complete the byte comparison independently of the database, the final-prompt replay serialized the previously verified production evidence packs from `m9-after.json` through the actual adapter. It reconstructed exact excerpt text from the frozen files and used UUIDs of the same serialized length. Reconstructing the inputs from the earlier prompt and packs reproduced every captured baseline and development body byte count. This replay does not supply fresh held-out HTTP latency, retrieval rankings, or model outcomes.

| Matched question slice | Full JSON request bytes, production before → after | Full JSON bytes, same current instructions in both arms | Estimated evidence tokens | Duplicate lines | Essential lines / 1,000 estimated tokens | Context budget used |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development (6) | 59,749 → 61,819 | 62,953 → 61,819 | 11,835 → 11,635 | 18 → 0 | 7.21 → 7.37 | 83.72% → 82.00% |
| Held-out (11) | 104,675 → 108,393 | 110,549 → 108,393 | 20,953 → 20,575 | 48 → 0 | 6.19 → 6.51 | 79.95% → 78.25% |
| All overlap cases (5) | 52,332 → 51,712 | 55,002 → 51,712 | 10,438 → 9,860 | 66 → 0 | 14.93 → 15.83 | 88.04% → 82.23% |

The revised question instructions add 534 serialized bytes per request. Holding the instructions fixed isolates deduplication and meets the 5% serialized-byte gate on the overlap slice (**5.98% smaller**, with every unique line preserved). The original versus current production bodies are **1.18% smaller** on that slice. They grow across all matched questions because the revised instructions apply to questions without overlap. The density improvement is 6.0%, below its separate 8% target. The comparison does not expand the context budget or remove unique evidence to reach either threshold.

The archived matched-question HTTP p50/p95 before and after were 407/11,238 → 601/12,035 ms in development and 246/10,248 → 329/10,336 ms held-out. The five-case subset's maximum shifted from 9,659 to 12,035 ms, a 24.6% apparent p95 increase. Both maxima came from U3. In the fresh development capture U3 took 10,426 ms, an 8.0% increase over the wire baseline. The timing lane is provider-disabled and excludes question wire construction. Other large moves, including U5, occurred across both revisions in separate runs. These small mixed-load samples establish unstable tail timings. They leave the latency gate open pending healthy paired runs.

### Relevance diagnosis and hybrid decision

Among the held-out positive endpoint tasks, 764 unique lines fell outside the labeled files, 580 came from labeled files but outside essential ranges, and 139 were essential. These counts use the manually labeled gold boundary. Unlabeled source can still be useful context. The development comparator explains the failure modes. Keyword contributed 718 off-file lines and 247 same-file off-range lines. The compiler brought off-file lines down to 289 while same-file off-range lines rose to 315. A file can rank correctly while broad symbol or chunk boundaries spend budget on neighboring code. In the existing held-out comparison, graph expansion reduced both file and line recall relative to keyword. The combined evidence implicates candidate file ranking, graph expansion, range selection and budget allocation. It does not quantify each factor's independent causal effect.

The hybrid starts with up to four distinct keyword files, clips each first hit to eight lines, then packs adaptive ranges and lexical fallback with overlap removed. Changes keep their existing paired-revision policy. The candidate was fixed before examining held-out outcomes. All policies use the same 900 estimated-token ceiling.

| Policy | Development file / line recall | Development precision / density / p95 ms | Held-out file / line recall | Held-out precision / density / p95 ms |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 66.7% / 47.9% | 9.6% / 9.83 / 561 | 70.8% / 32.9% | 8.0% / 7.97 / 532 |
| Compiler | 77.3% / 74.3% | 38.3% / 38.54 / 718 | 45.8% / 34.8% | 10.8% / 11.62 / 702 |
| Adaptive | 82.7% / 74.7% | 48.5% / 48.47 / 734 | 62.5% / 42.3% | 12.3% / 12.16 / 2,549 |
| Hybrid | 84.6% / 71.3% | 20.6% / 21.94 / 1,232 | 75.0% / 43.6% | 11.4% / 12.27 / unavailable |

The held-out hybrid row is an archival re-pack of the already packed keyword and adaptive rankings with frozen source and the identical budget. It excludes candidates truncated in the original packs and cannot establish fresh retrieval latency or candidate parity. It lost essential lines on U5 and P4 and gained them on P5. The full development run recovered more files while losing 3.4 points of line recall and 27.9 points of precision relative to adaptive. Together with critical-step and latency uncertainty, this blocks promotion. Keep existing production ranking.

### Answerability boundary and next verification

The production validator now labels model abstention explicitly, rejects a response that both abstains and asserts claims, and returns insufficient evidence if every claim admits it is unresolved. Focused model doubles exercise supported, partial, unsupported, mistaken abstention, missing citations, foreign IDs and valid but semantically unsupported citations. The last case deliberately demonstrates that a valid ID carrying a false statement can pass structural validation. A supported pack can still receive an incorrect abstention. The backend has no independent entailment oracle. The earlier unsupported held-out snippets establish that the questions can retrieve text, while the mock tests establish the handling of an insufficient decision with the provider path active.

The [bounded evaluation protocol](MILESTONE_9.md#bounded-model-evaluation-protocol--prepared-pending-authorization) reserves at most 10 later inference requests. It has not been executed. Live unsupported-answer and false-abstention rates, independent critical-relationship judgments, full held-out hybrid replay and the broader negative cohort remain open.

## Frozen inputs

| Repository | Scope | Revision |
| --- | --- | --- |
| Understood | Python API, worker and TypeScript frontend | `4eca6ee111152e46537e521db8cd5038f18ac0a4` |
| Understood before comparison | Python import-resolution change baseline | `c67898fac8b71566c78a586d0488821cffd98316` |
| [ItsDangerous](https://github.com/pallets/itsdangerous/tree/096c8d42545d3b68ea21a4f890fb2b2d8979c0bd) | Python signing and serialization library | `096c8d42545d3b68ea21a4f890fb2b2d8979c0bd` |
| [p-limit](https://github.com/sindresorhus/p-limit/tree/7d14b3f04aa990f621a853e24e2a4b796baf1ec9) | JavaScript concurrency utility | `7d14b3f04aa990f621a853e24e2a4b796baf1ec9` |
| [idb](https://github.com/jakearchibald/idb/tree/77dd8bebf3669bbce9628e470a021ff63eb4acaf) | TypeScript IndexedDB wrapper | `77dd8bebf3669bbce9628e470a021ff63eb4acaf` |

The manifest freezes 24 tasks, six per repository, with 12 tuning and 12 held-out tasks. It includes exact symbols, cross-file walkthroughs, architecture, change, impact, tests, and contextual questions, plus ambiguous symbols and four held-out insufficient-evidence cases. Gold labels include revision side, path, source range, symbol where applicable, annotated relationships with provenance, and expected uncertainty. Seeded modes receive the manifest's explicit UI-style anchor and optional selected path. The runner never passes gold source ranges or relationship labels to a ranker. Selected capability inputs and task type are legitimate additional context, so seeded and unseeded comparisons should be interpreted accordingly.

## Reproduce

From the project root, use the locked API environment, an already migrated local PostgreSQL database, and the locked web dependencies for the TypeScript probe. The commands use PowerShell on Windows. On Linux use the corresponding `apps/api/.venv/bin/python` and enable the equivalent source-sharing environment setting.

```powershell
$bench = 'test-results/understoodbench'
New-Item -ItemType Directory -Force $bench | Out-Null
git clone --no-checkout --depth 1 --branch 2.2.0 https://github.com/pallets/itsdangerous "$bench/itsdangerous"
git clone --no-checkout --depth 1 --branch v6.2.0 https://github.com/sindresorhus/p-limit "$bench/p-limit"
git clone --no-checkout --depth 1 --branch v8.0.3 https://github.com/jakearchibald/idb "$bench/idb"
$api = 'apps/api/.venv/Scripts/python.exe'
$env:UNDERSTOOD_ALLOW_SOURCE_SHARING = 'false'
& $api benchmarks/understoodbench.py --repos $bench --output "$bench/base.json" --chunks-output "$bench/chunks.json"
& $api benchmarks/understoodbench.py --repos $bench --budget 450 --output "$bench/compact.json"
& $api benchmarks/understoodbench.py --repos $bench --modes adaptive-budget --output "$bench/adaptive-budget.json"
& $api benchmarks/semantic_probe.py --repos $bench --output "$bench/semantic.json"
& $api -m pytest -q benchmarks/test_understoodbench.py benchmarks/test_semantic_adapter.py
```

Git reads exact objects through `git archive` and the existing ingestion filters. The runner does not check out, build, import, install packages from, or run tests in evaluation repositories. PostgreSQL projection and chunk indexing run inside a transaction that is rolled back. Raw results and source chunks go to the ignored output directory. The JSON report includes per-task scores, selected ranges, missed ranges, effective policy, relationship provenance, and latency.

## Scoring

- All methods share a 900 estimated-token ceiling, plus a 450-token stress run. The estimator charges UTF-8 bytes rounded up per line at four bytes per token and includes range coordinates. It is independent of any model tokenizer.
- File relevance is binary. MRR and nDCG use first occurrence per revision and path. Symbol recall credits labels or evidence at the annotated symbol anchor. Range precision and recall score unique source lines and preserve revision side. Essential evidence density is relevant lines per 1,000 estimated tokens.
- Relationship metrics compare kind, endpoints, and provenance on tasks with annotated edges. The runner credits a graph edge only where the pack includes its source call/import site and the indexed target definition anchor. Edge labels are sparse and unjudged relationships appear as non-gold, so precision is conservative. These are static facts and inferences. They provide no execution guarantee.
- Insufficient and ambiguous cases are reported separately from positive recall. Retrieving any text does not establish answerability. A returned pack on an insufficient case counts as a false supported state in this evaluation.
- The current compiler path is compared with exact-only extraction, production keyword and graph search, incoming call priority, task-specific routes, overlap deduplication, and a first-pass/expansion policy. Change-aware selection uses the existing before/after comparison. One-sided policies have no way to retrieve the base revision, which is a measured workflow gap.

## Deterministic retrieval results

Held-out macro averages at the 900-token ceiling. Percentages exclude tasks without the corresponding gold labels. Latency includes selection and evidence packing, excludes indexing, and mixes first and later calls on one Windows development host.

| Policy | File R | Symbol R | Line R / P | Edge R / P | MRR / nDCG | Essential lines / 1k | p50 / p95 ms | Line R at 450 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyword | 70.8% | 25.0% | 32.9% / 8.0% | 50% / 100% | .542 / .570 | 7.97 | 88 / 333 | 11.6% |
| Graph | 66.7% | 25.0% | 29.6% / 7.1% | 0% / 0% | .521 / .509 | 7.14 | 278 / 9,586 | 11.6% |
| Context Compiler | 45.8% | 33.3% | 34.8% / 10.8% | 0% / 0% | .542 / .438 | 11.62 | 65 / 534 | 21.5% |
| Exact only | 25.0% | 33.3% | 23.9% / 41.6% | 0% / — | .375 / .278 | 45.65 | <1 / 1 | 16.6% |
| Reverse-first | 58.3% | 41.7% | 38.1% / 10.5% | 50% / 100% | .542 / .524 | 10.21 | 71 / 476 | 21.5% |
| Task-adaptive | 62.5% | 41.7% | 42.3% / 12.3% | 50% / 100% | .542 / .557 | 12.16 | 77 / 1,803 | 23.4% |
| Task-adaptive + dedup | 62.5% | 41.7% | 42.3% / 12.3% | 50% / 100% | .542 / .557 | 13.20 | 67 / 1,901 | 23.4% |
| Progressive expansion | 62.5% | 41.7% | 32.2% / 10.0% | 0% / 0% | .542 / .557 | 10.35 | 121 / 1,789 | 22.7% |

Tuning line recall in that order was **47.9%, 51.8%, 74.3%, 43.8%, 61.3%, 74.7%, 74.7%, and 64.0%**. The graph pass took effect on **14/24** tasks (6 tuning, 8 held out); the other 10 fell back to keyword. On U1, effective graph retrieved 28% of essential source lines versus 10% keyword and 69% compiler. This is a different frozen revision and budget from the initial eight-range audit. A useful graph result on U1 does not generalize to the held-out average. The compiler comparator used keyword when no inspection anchor was supplied (8/12 held out). The adaptive route used change comparison once, incoming references four times and keyword seven times on held-out tasks.

All deterministic policies were correct on 8/12 held-out states. Exact-only returned insufficient for U4, I4, P4, and D5, which have no supplied anchor. Every other deterministic policy returned some evidence for all four unsupported queries (U6, I6, P6, D6). On ambiguous I3, the seeded policies identified ambiguity, while keyword and graph returned evidence without identifying it. This makes state accuracy visible separately from recall.

Paired comparison helped U4 (42% to 76% from compiler to adaptive). Incoming priority helped U5 (62% to 88%) but lost evidence on other tasks such as U1 (69% to 59%). Deduplication reduced redundant cost without observed recall loss. Early expansion exchanged coverage depth for orientation, and dropped U5 from 88% to 0% and P3 from 100% to 0% at this ceiling. The 450-token stress run confirms that budget reductions are not quality-neutral. A more selective expansion or budget gate needs another evaluation before adoption.

An adaptive budget capped exact and contextual questions at 450 estimated tokens and retained the 900-token ceiling elsewhere. Held-out mean cost fell from **862 to 636 tokens** (26%), while line recall fell from **42.3% to 36.7%** and file recall from **62.5% to 50.0%**. U3 dropped from 100% to 70% in tuning, and P4 dropped from 44% to 0% held out. The other per-task line scores were unchanged. The cheap route needs an evidence-sensitive escalation signal before promotion.

The fresh application analysis and PostgreSQL indexing took approximately **10.3 s** for Understood (125 files, 1,130 chunks), **11.4 s** for its base (125 / 1,129), **1.1 s** for ItsDangerous (28 / 195), **0.4 s** for p-limit (8 / 51), and **1.8 s** for idb (24 / 233). These are fixture-local timings including database writes; they are not production import or refresh measurements.

## TypeScript semantic enrichment

### Phase 2 shadow evaluation

Run the existing locked TypeScript 5.9.3 adapter against the pinned idb and Understood sources and controlled fixtures:

```powershell
& $python benchmarks/semantic_probe.py --repos $repos --output "$repos/m9-semantic-shadow.json"
```

The runner builds the production parser and graph baseline before invoking TypeScript. Four additional source-defined probes cover idb's `wrap` call at `src/entry.ts:71`, Understood's imported `api` function, a call through an interface, and a route registration argument. An explicit line anchor prevents choosing the last substring of a repeated identifier. The first idb attempt without a line selected the barrel export occurrence and missed its call target.

| Probe | Production graph | TypeScript shadow result |
| --- | --- | --- |
| idb `wrap` call | Inferred target at the implementation, line 186 | Correct file, overload declaration at line 178. The implementation range remained missing from the semantic result. |
| Understood `api` call | Inferred target at `api.ts:50` | Same exact declaration line |
| Interface dispatch | Static import of the interface file, no call target | Interface method declaration. Multiple concrete implementations exist, and the probe establishes no runtime receiver. |
| Route registration | Static import of handler module, no related call target | Handler declaration from passed symbol. HTTP method, path and framework behavior remain outside this result. |

Across all 12 probes, TypeScript matched expected definition paths and states, including the original alias, re-export, ambiguous and missing-module cases. This is 10/10 positive file targets and two correct abstentions. All emitted definitions passed snapshot path, line and source-text checks. On the four added declaration anchors, the graph's call edges covered 2/4 exact lines and 2/4 target files, while the shadow covered 3/4 exact lines and 4/4 files. This compares small declaration selections, with different provenance for graph calls and TS definitions. It is not a downstream retrieval or runtime relationship score. There is no independently labeled end-to-end execution trace, route-discovery, capability recall or relationship-precision cohort yet.

The semantic batch used 2,268 ms and peaked at 125,012 KiB process RSS, including Node and the existing TypeScript package. The idb call probe took 658 ms versus 431 ms for native full analysis and projection; Understood took 427 ms versus 127 ms. The native single-edit runs took 75 ms with 11/12 analyses reused and 36 ms with 10/11 reused, respectively. Each semantic probe rebuilt its service. Semantic incremental performance and integrated indexing p95 are therefore unverified. No dependency was added. The shadow host reads only retained virtual source and explicitly supplied alias mappings. It does not read repository configuration or execute project code.

Keep semantic enrichment experimental. A correct declaration can miss the implementation range or say nothing about the runtime receiver. The small probe does not establish ≥98% precision on admitted targets, the held-out trace and capability requirements, or ≤15% integrated p95 overhead. No graph emitter or production retrieval change was adopted.

The [adapter](benchmarks/semantic_adapter.cjs) ran TypeScript **5.9.3** through the installed Apache-2.0 package. The same snapshots were separately analyzed by Understood's current parser and graph. Seven controlled cases and one real pinned idb query passed. The JavaScript process spent approximately **1.9 s** across the eight independent language-service lifecycles in this probe. This is not a cold production indexing comparison.

| Probe | Existing graph | Semantic result |
| --- | --- | --- |
| Relative import | Finds implementation via inferred call | Finds the same function definition |
| Configured path alias | Unresolved | Resolves `src/store.ts:1` through supplied alias |
| Re-export | Finds intermediary module | Finds implementation in `src/store.ts:1` |
| Missing module | Unresolved | Keeps local import declaration separate; no implementation |
| Ambiguous star exports | No resolved implementation | Ambiguous; suppresses target |
| Type-only import | Static import edge | Resolves interface; tagged as a type |
| Incoming references | Projected relationships are selectively modeled | Finds references from both supplied consumers |
| Frozen idb `openDB` | Finds barrel import; call unresolved | Finds `src/entry.ts:65` and caller references |

The host accepts only retained virtual source with validated relative paths and explicitly supplied aliases. It does not read target tsconfig files, ambient modules, libraries, packages or plugins. It has a bounded input and subprocess timeout. Reported definitions and references are static semantics, and type results are distinct from value declarations. The probe does not publish graph edges. Production enrichment would additionally need revision and range validation, cache identities, wider real-repository precision checks, and lifecycle measurements.

## Local rankers

Both models use [Model2Vec](https://pypi.org/project/model2vec/0.12.1/) and the supplied source chunks. [rank-bm25](https://pypi.org/project/rank-bm25/0.2.2/) is the external comparator. It was chosen over Semble for a direct same-chunk lexical baseline with fewer dependencies. No comparison against Semble's full hybrid retrieval stack was made. Model2Vec and the Potion Code weights are MIT-licensed; rank-bm25 is Apache-2.0. No dependency was added to the app.

Install the comparison dependencies in an isolated directory and download only the three data assets at each pinned revision. The runner checks all six SHA-256 values in [local_rankers.py](benchmarks/local_rankers.py) before loading the weights. Package and asset downloads go to PyPI and Hugging Face, respectively. During the actual comparison, the model is loaded from disk with Hub offline mode. Repository source is not transmitted.

```powershell
uv pip install --python $api --only-binary :all: --target "$bench/ranker-deps" 'model2vec==0.12.1' 'model2vec-rs==0.6.0' 'rank-bm25==0.2.2' 'psutil==7.2.2' 'numpy==2.1.3' 'tokenizers==0.22.2' 'safetensors==0.6.2'
$models = @{
  'potion-code-16M' = '1b0ff71095656b23306542bbad34a09109673720'
  'potion-code-16M-v2' = 'e9d2a44ca6a05ac6685f3b23709ea57eb7352d5b'
}
foreach ($name in $models.Keys) {
  $revision = $models[$name]
  $folder = "$bench/$name"
  New-Item -ItemType Directory -Force $folder | Out-Null
  Set-Content -Path "$folder/revision.txt" -Value $revision -Encoding ascii
  foreach ($file in 'config.json', 'tokenizer.json', 'model.safetensors') {
    Invoke-WebRequest "https://huggingface.co/minishlab/$name/resolve/$revision/$file" -OutFile "$folder/$file"
  }
}
& $api benchmarks/local_rankers.py --assets $bench --deps "$bench/ranker-deps" --chunks "$bench/chunks.json" --output "$bench/local.json"
& $api benchmarks/understoodbench.py --repos $bench --external "$bench/local.json" --output "$bench/combined.json"
```

The recorded run used CPython 3.13.5, the pinned packages above, and local model/extension wheels verified against PyPI's SHA-256 values in a benchmark-only directory. It used an already available Hugging Face Hub 0.33.1 client for local-only operation. The supported dependency install above resolves the model package's declared Hub dependency (at least 1.0). Hub transport was not exercised. One BLAS thread was used. The ranker uses dot product on normalized Model2Vec embeddings and Okapi BM25 over case-folded word tokens on identical chunks. Re-scoring verifies ordered chunk content hashes before applying the same source budget. Every local ranker sees only target-side chunks.

The database held **26 cached document vectors** matching corpus chunk hashes (one provider-key namespace). [The current semantic search](apps/api/app/retrieval/search.py) caches document vectors and calls its embedder for the query. No cached query vectors were available for this suite, so a remote ranking comparison was unavailable. No remote requests were made.

| Ranker | Held file R | Symbol R | Line R / P | MRR / nDCG | Essential lines / 1k | p50 / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Potion Code 16M | 85.4% | 41.7% | 38.2% / 7.8% | .667 / .644 | 8.63 | 0.79 / 1.97 |
| Potion Code 16M v2 | 81.3% | 50.0% | 42.8% / 9.0% | .625 / .648 | 10.11 | 0.78 / 1.88 |
| Okapi BM25 | 50.0% | 8.3% | 21.5% / 4.2% | .292 / .362 | 4.74 | 1.65 / 14.83 |

Tuning line recall was **49.7%, 49.7%, and 33.1%**. All three failed the four held-out abstention cases and the tuning ambiguity case. On held-out annotated relationships, each had zero recall and no qualifying predicted edges; precision was undefined. V2 helped paraphrase and impact tasks (I4, D4, D5) but retrieved none of U1's gold source and only 2% of D1's. The adaptive deterministic path covered 69% and 98% on those tasks. Local ranks may be useful as a bounded fallback, but the suite does not establish when to trust them.

| Understood-only CPU measurements | Assets | Process RSS after index | Cold load¹ | Index | First query | Median warm query | Simulated refresh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Potion Code 16M | 62.3 MiB | 161.9 MiB | 2,608 ms | 444 ms | 148 ms | 0.49 ms | 1.03 ms |
| Potion Code 16M v2 | 32.0 MiB | 192.6 MiB | 2,915 ms | 895 ms | 21 ms | 0.50 ms | 0.90 ms |
| Okapi BM25 | — | 41.9 MiB | 18 ms | 206 ms | 1.66 ms | 3.73 ms | — |

¹ Model load includes checksum verification. Each ranker ran in a fresh process, whose initial RSS was about 36 MiB after importing NumPy and psutil. These are one-host observations with no filesystem cache flush and no peak-RSS sampling. Each dense float32 matrix for Understood held 1,130 × 256 values (1.10 MiB). Each dense run encoded 1,119 unique hashes and, in an in-process refresh simulation, reused all 1,119 plus encoded one new chunk. This measures targeted encoding with an in-memory lookup. It does not establish production persistence, incremental wall-clock refresh, or replacement economics against Gemini. Local query timing excludes database retrieval, unlike the production keyword/graph timings. Full metrics for all four repos are in the emitted ranker JSON.

## Per-task source coverage

Percentage of required source lines retrieved at 900 estimated tokens. The manifest maps IDs to queries and exact revision-scoped ranges. A dash indicates an uncertainty case without positive line labels. Rank, precision, provenance, state, misses, timings, exact-only, reverse-first, and dedup results are available per task in the JSON outputs.

| Task | Split | Keyword | Graph | Compiler | Adaptive | Progressive | Potion 16M | Potion v2 | BM25 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| U1 | Tune | 10 | 28 | 69 | 69 | 59 | 0 | 0 | 10 |
| U2 | Tune | 0 | 0 | 0 | 0 | 17 | 0 | 0 | 0 |
| U3 | Tune | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 0 |
| U4 | Held | 42 | 39 | 42 | 76 | 76 | 39 | 0 | 0 |
| U5 | Held | 85 | 62 | 62 | 88 | 0 | 32 | 32 | 0 |
| U6 | Held | — | — | — | — | — | — | — | — |
| I1 | Tune | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 0 |
| I2 | Tune | 27 | 27 | 51 | 51 | 51 | 24 | 24 | 24 |
| I3 | Tune | — | — | — | — | — | — | — | — |
| I4 | Held | 0 | 0 | 0 | 0 | 0 | 94 | 44 | 0 |
| I5 | Held | 70 | 70 | 70 | 70 | 70 | 0 | 70 | 70 |
| I6 | Held | — | — | — | — | — | — | — | — |
| P1 | Tune | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| P2 | Tune | 20 | 20 | 100 | 100 | 100 | 20 | 20 | 20 |
| P3 | Tune | 100 | 100 | 100 | 100 | 0 | 100 | 100 | 100 |
| P4 | Held | 44 | 44 | 44 | 44 | 52 | 19 | 19 | 44 |
| P5 | Held | 21 | 21 | 60 | 60 | 60 | 43 | 62 | 21 |
| P6 | Held | — | — | — | — | — | — | — | — |
| D1 | Tune | 24 | 45 | 98 | 98 | 74 | 2 | 2 | 24 |
| D2 | Tune | 0 | 4 | 0 | 4 | 4 | 0 | 0 | 4 |
| D3 | Tune | 45 | 45 | 100 | 100 | 100 | 100 | 100 | 82 |
| D4 | Held | 0 | 0 | 0 | 0 | 0 | 36 | 73 | 36 |
| D5 | Held | 0 | 0 | 0 | 0 | 0 | 42 | 42 | 0 |
| D6 | Held | — | — | — | — | — | — | — | — |

The first and combined 900-token runs matched on selected spans, token estimates, states, and relationships for all 192 deterministic task/policy pairs. Understood's U2 test-discovery query remains a strong example of poor end-to-end coverage despite source being present. D2 still needs callers or test relevance information beyond small lexical or graph gains.

## Adoption and limits

1. **Adopt the offline evaluation gate.** The biggest measured product-quality gap is detecting when snippets fail to establish an answer. Keep factual generation review separate. Twenty-four cases, four related language ecosystems, one tuning ambiguity case, and one reviewer are a bounded baseline. Broader repositories and alternative gold evidence are needed before making general quality claims.
2. **Rank overlap deduplication and targeted context selection highest for production follow-up.** Deduplication improved evidence density, while paired change and reverse-first retrieval helped concrete cases. Across tasks, adaptive selection trades file recall for line recall and leaves the abstention issue unresolved. The progressive variant introduced severe individual regressions. None of the evaluated policies replaces the production retrieval defaults in this milestone.
3. **Retain TypeScript enrichment as an offline experiment.** Alias and barrel improvements are real on the cases tested. Exact source mapping, false-resolution rates and indexing overhead still need wider evaluation before a new semantic emitter affects the graph. Keep SCIP, Pyright, SolidLSP, Coverage.py and testmon deferred.
4. **Keep local embeddings optional for evaluation.** Potion v2 retrieved relevant source missed by the deterministic policies, but underperformed on the cross-component test cases and could not signal missing evidence. Avoid a second production index. Keep existing embeddings, providers, and Pydantic AI's experimental status.

Verification with the migrated PostgreSQL test enabled passed **28 focused tests**, including benchmark score provenance, TypeScript path rejection, production graph expansion, architecture, compiler, project context, and change comparison. Ruff and `git diff --check` passed. No application source, snapshot/cache formats, provider configuration, or frontend was changed.

```powershell
$env:UNDERSTOOD_TEST_DATABASE = '1'
& $api -m pytest -q benchmarks/test_understoodbench.py benchmarks/test_semantic_adapter.py apps/api/tests/test_architecture.py apps/api/tests/test_retrieval.py apps/api/tests/test_context_compiler.py apps/api/tests/test_project_context.py apps/api/tests/test_development.py
```
