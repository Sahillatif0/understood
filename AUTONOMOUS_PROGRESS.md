# Understood autonomous progress

[Project checklist](AUTONOMOUS_TODO.md)

## Current objective
Produce the first useful, independently source-graded live lesson through the V4.5 workspace.

## Citation checkpoint
- Dedicated branch, based on `ff86cab`; main unchanged. The opt-in ordinary adapter gives each
  excerpt an explicit request-local key and rejects numeric, unknown, and duplicate references.
  Exact issued keys resolve to their original evidence IDs. No guessed remapping. Existing provider
  defaults, transport and strict experiment are unchanged.
- Full API suite: 240 passed, 22 skipped. The isolated cold route preflight verified the two
  approved MyPortfolio windows against Git and the index, then captured the wire without egress.

## Live result: citation keys passed; source grounding did not
- One physical Groq GPT-OSS 120B Low request, no retries/fallback/embedding/image calls. HTTP 200,
  finish `stop`; 1,429 input and 388 output tokens (81 reasoning), 2,757 ms adapter,
  3,657 ms endpoint. The seven separate reserved requests were untouched. Remote source sharing
  was reset and rechecked.
- The app accepted two facts; every returned key belonged to the exact request. Independent
  source review found the link-behavior fact supported. The list-rendering fact was true across
  the two excerpts but its only citation points to the data declaration, not the rendering code.
  Thus reference integrity passed, but citation sufficiency failed one of two facts.
- The model added a bookshelf analogy and comparison structure. It supplied no experiment.
  The analogy gets optional links across, though “genre” does not explain tools especially well.
  This is not a verified interactive lesson or evidence of alpha readiness.
- Cache-only API reopening returned identical facts and teaching, with zero new model calls.
  Playwright/Chromium crashed before the isolated production page rendered; desktop, mobile and
  interaction remain unverified in this run.

## Follow-up candidate
The follow-up candidate now asks for clause-by-clause support and requires the implementation
excerpt for behavior, alongside any declaration needed to support the same fact. The transport
test verifies both references survive into a single claim. Full API suite: 241 passed, 22 skipped;
focused Ruff passed. This tests the request and mapping, not model compliance.
## Second live run: the original citation gap closed
- Same pinned source and cold-cache path, new clause-level instruction. One more authorized
  physical call, no retries. HTTP 200, Groq GPT-OSS 120B Low, finish `stop`; 1,484 input,
  500 output (116 reasoning), 4,136 ms adapter and 5,356 ms endpoint. Total for the two
  new experiments: two calls; seven separate reserved slots untouched.
- All three facts used valid keys. Heading/profile link and conditional list markup were
  verified against their exact citations. The list now cites both its data and rendering.
  The third claim correctly cites the link target and referrer policy; `_blank` requests
  a new browsing context, usually a tab, rather than guaranteeing a tab for every browser.
  No analogy or experiment was authored. This is a source-backed explanation with a minor
  wording caveat, not an interactive-teaching pass.
- Cached reopening via the app returned identical content with zero new model calls.
  Sharing was restored and checked.
- Edge rendered the saved lesson at desktop and 390px. Keyboard step selection and the
  Simple/Detailed/Technical control passed, including retaining the active step. The mobile
  viewport did not overflow. Screenshots confirm the UI renders generic step cards. Source
  citations appeared, but the click verifier did not observe the expected file response;
  navigation remains unverified (not a confirmed app defect).

## Next
Inspect the source navigation state change rather than requiring a network response, then verify the actual target file and revision without provider egress.
For the next teaching-quality experiment, require one interaction that explains a source-backed
decision, such as toggling whether a project has a URL and predicting whether a link appears.
Do not promote this opt-in path or infer generalization from one fixture.

## Offline milestone: source-backed predictions
- Added a reusable, structured yes/no exercise with two contrasting cases. Feedback reuses a cited
  claim at the selected explanation depth. Changing the case clears the old answer; changing
  depth preserves the case and answer. It is a simulation, not a project runtime execution.
- Server normalization discards unknown or unresolved claim references, invalid cases and unknown
  fields. It is not a semantic proof that an authored case follows from a claim.
- Tested the conditional-link rule from MyPortfolio: a sample project row remains visible, while
  the link only appears if it has an address. The fixture is author-written and sends no provider
  calls. Provider prompts and production defaults are unchanged; automatic authoring is not enabled.
- API: 242 passed, 22 skipped. Web typecheck and focused Biome passed. Chromium exercised the
  actual teaching component: wrong and right predictions, both cases, keyboard input, feedback,
  390px layout, depth persistence, and file/line handoff to the caller. Actual workspace source
  inspector navigation remains a separate check. Reproduce after installing the web dependencies:
  `python apps/web/tests/v45_prediction_browser.py --output /tmp/understood-prediction`
  (Playwright Chromium installed, or pass `--chromium PATH`).
- Next: verify the real workspace citation jump and prepare a separately scoped authoring trial
  that compares generated contrasting cases against this manually grounded reference.

## Next experiment: generalization before provider tuning
- MyPortfolio is a regression only. Five new offline transfer/abstention cases pass against the
  same answer pipeline: TypeScript lookup, Python job state, Rust aggregation, configuration,
  and an unanswerable runtime-delivery question. These are authored doubles, not model quality
  scores. Current API suite: 247 passed, 22 skipped. No inference for this milestone.
- Freeze a held-out cross-project suite before any authoring run. Reuse the end-to-end form,
  async handoff, misconception correction and runtime-unknown questions in
  `apps/web/tests/V4_REAL_WORLD_PILOT.md`; add a revision comparison that cites both versions
  independently. Keep exercise optional: two contrasting outcomes where code establishes a
  decision, a plain explanation for simple lookups, and an explicit evidence gap for runtime
  unknowns. Reject fabricated facts and simulations represented as observed behavior.
- Start with an offline capture to verify exact source and prompt. Compare the configured
  Groq and ChatGPT paths on the same frozen questions, evidence, output requirements and rubric
  where their interfaces allow it. Separate transport failures, invalid artifacts, semantic
  mistakes, and useful teaching. Record physical calls and costs independently. No automatic
  fallback; no new live inference or sharing without a scoped approval.
- Follow-up source check: the production workspace displayed the citation but did not open
  the expected Advanced inspector in the test. The component callback passed in the fixture;
  the full workspace result remains unverified. A direct source endpoint check was interrupted
  by the local computer reconnecting.

## Offline authoring path
- Added a default-off prediction authoring flag at the existing answer pipeline. It requests
  an exercise in the same generation call, only when the cited rule supports both outcomes.
  Normal requests do not ask for this and drop unsolicited predictions while preserving the
  explanation. No production route enables the flag. No prompt, provider or cache default changed.
- 247 API tests passed, 22 skipped, including transfer and default-off checks. Independent
  focused lanes passed: 87 provider/consent/compact checks and 18 teaching/transfer checks.
  These runs made no provider calls. No live authoring, shipping or general teaching claims yet.

## First low-clutter UI pass
- Practice is collapsed until chosen. It presents one sample and one decision at a time;
  the alternative is a secondary action. Feedback and a source link appear after the answer,
  and the explanation depth control preserves progress. Preserved Field Guide colors and type.
- Chromium covered collapsed-first behavior, keyboard opening/answering, both samples,
  feedback, depth persistence, citation callback, and no overflow at 320px and 390px.
  Web typecheck and focused Biome passed. No inference.
- The workspace's source API resolved the expected file and revision and returned the
  excerpt starting at line 28 with the rendering condition. This confirms the backend lookup.
  The full click-to-inspector interaction is still open. Next UX pass: check the long
  explanation and inspector together, then validate content load with learners.

## Short-first answer view
- Standard reading blocks show one explanation and its citation first. Previous/Next reveal one
  idea at a time; the full step map and analogy are optional. Existing authored storyboards
  remain unchanged, and the source and depth control stay available.
- Offline Chromium verified the initial mobile view, keyboard Next, Previous, direct step
  selection, opening the analogy, prediction feedback and citation handoff. Screenshots reviewed.
  Focused Biome and web typecheck passed. Legacy browser scripts were adjusted for the new
  disclosure; their full environment-dependent scenarios were not rerun.
- No live provider usage or deployment. The actual workspace citation click remains separate
  from this fixture's verified callback and the direct source API check.

## Parallel verification checkpoint
- **Evaluation:** frozen five synthetic questions across a handoff/misconception, state choice,
  short lookup, historical comparison, and runtime evidence gap. The runnable preflight emits
  the case and fingerprint only; it never includes the independent rubric or dispatches.
  See `benchmarks/teaching_holdout`. Two preflight tests and 91 focused teaching/provider tests passed.
- **Source jump:** the current Workspace passed a Chromium regression at 390px with a synthetic
  cached lesson. A keyboard citation click opens Advanced and requests the exact pinned revision,
  encoded file path and line 28, then displays the excerpt. No app fix was needed for this
  reproduction. The earlier MyPortfolio run remains inconclusive, not a confirmed defect or pass.
  Reproduce with `python apps/web/tests/v45_workspace_citation_browser.py`.
- **Mobile reading:** in Simple depth, citations use a plain “Source” label, filename and line,
  instead of a full implementation path. A previously failing 44px tap-target assertion now
  passes at 320px and 390px using real touch emulation in the fixture. Technical depth retains
  the exact path and full range. Grounded explanation and source callback are unchanged.
  No provider requests in any lane.

## Matched provider preflight
- Replayed two frozen synthetic cases through both existing provider serializers using only
  mock HTTP responses. The instruction, question, cited evidence and JSON-object request format
  match; no rubric reaches either adapter. Checked a prediction and a case that should abstain.
  These results prove request/response plumbing only, not teaching quality.
- Provider differences stay visible: Groq's ordinary structured path uses a 650-token
  completion limit and no explicit effort on the wire; ChatGPT requests low effort with no
  server completion cap. A live comparison must report transport failures and usage separately.
- Full API suite: 249 passed, 22 skipped. Zero outbound provider calls. Keep real-repo data
  outside this pilot; if separately authorized, start with only the synthetic held-out exercise,
  one request per approved provider, no retries or automatic switching.
- Independent browser fixture: a paused-run lock decision, not the project-link rule, passed
  keyboard/touch at 320px and 390px, including opposite outcomes, feedback reset, depth
  switching and the source callback. The original exercise still passes. This is author-written
  synthetic UI evidence, not proof of live AI authorship or an actual source server.

## Held-out live prediction checkpoint
- Approved scope was one Groq call on the synthetic paused-job case and one ChatGPT call
  only if Groq failed the exercise. The transport verified exact input. No real repo source
  was sent, no retries, and no provider defaults changed.
- Groq JSON-object mode returned HTTP 200, finish `stop`, 1,029 input and 388 output tokens,
  2,592 ms elapsed. It accurately explained the finished-run branch and cited it; it omitted
  the interactive prediction and the contrasting paused case. Pass for the factual statement,
  fail for the exercise milestone.
- The authorized conditional ChatGPT Responses call requested Terra, returned HTTP 200 at the
  transport, then a terminal error without a model lesson. The app fell back to source excerpts.
  Served model and usage are unknown. 7,224 ms elapsed. This is a provider failure, not a
  teaching-quality comparison. Exactly two inference dispatches total for this held-out run.
- No live AI-authored exercise was verified. Do not retry on the same case without new scope.
  Keep independent offline work separate from transport diagnosis.

## Direct offline continuation after the Codex handoff

- Reproduced all six frozen question packets from pinned MyPortfolio, TuraVil and
  Understood Git objects. The four benchmark preflight tests passed. These hashes
  establish reproducibility, not lesson quality.
- Added six regressions to the real answer pipeline: malformed illustrations,
  experiments and predictions are dropped without losing a valid cited explanation.
  The same inputs with an invented citation still fall back to source excerpts.
  Focused API suite: 102 passed, 1 skipped. Ruff passed for the changed test.
- No Codex tasks or live provider calls were launched. No production settings changed.
  The saved MyPortfolio lesson was located during the earlier handoff, but the
  click to the real indexed source inspector still needs an offline browser replay.

## Saved MyPortfolio citation and phone audit

- Replayed the saved three-claim MyPortfolio lesson in the actual Workspace UI, with
  recorded read-only data from the local index and all upstream requests blocked.
  Both citations match the indexed text and the pinned Git source at
  `010aa3acbc35ac8e183b72e45b82fcfaea6d870e` (lines 1–26 and 28–53).
- The existing UI requested the correct file, revision and line but initially scrolled to
  the top of Advanced, leaving the code below the fold. Citation jumps now focus and
  scroll to the loaded code section without animation. Ordinary file browsing still
  does not steal focus.
- Chromium passed a touch citation at 320px and a keyboard citation at 390px. The
  selected file and line were correct, source focus and viewport position were checked,
  and no page overflow occurred. Project overview and feature step position survived
  depth changes in the replay. The independent hand-authored implementation fixtures
  passed practice, feedback, source callback and depth preservation at both widths.
- Reproduce with `python apps/web/tests/v45_saved_citation_browser.py <record.json> --output <dir>`.
  The local record has `version`, `file` (including indexed `text`) and `lesson` (the
  saved answer); it is not checked in. Ruff, Biome and TypeScript passed.
- Real saved lesson/real indexed source in a browser replay; not a production API
  acceptance run. Practice was verified with test fixtures, not a live-authored exercise.
  No Codex, provider calls, source uploads, main changes, or deployment.

## Offline alpha readiness checkpoint

- Fresh disposable local PostgreSQL, migrated to head: **273 API tests passed, 4 skipped**.
  The skips are safe Linux worktree access checks on Windows. All 19 database-gated tests
  that had previously been skipped passed. This covers worker lease fencing, retry,
  failed projection rollback, prior snapshot preservation and publication at the API/DB
  level. The separate browser/operator failure-and-retry sequence is still open.
- Chromium passed both prediction fixtures and a new independent exercise of the actual
  FieldTrace component: reduced motion hides autoplay; normal motion restores it; enabling
  reduced motion while playing stops advancement; manual keyboard navigation still updates
  the source inspector. No page overflow at 320px/390px. The source is a fixture, not
  production trace provenance.
- One additional local holdout is frozen on a separate repository (Haqdaar): Lite Mode
  polling versus initial loading, plus an unanswerable runtime premise. Its evidence hash
  reproduced from two pinned windows; questions and rubric are separate. No live scoring.
- [Pilot protocol and exit criteria](docs/ALPHA_PILOT.md) is ready. UX validation still needs
  real learners; generation quality still needs a narrowly authorized new run. Public
  release remains blocked. No Codex, provider calls, source uploads, pushes, or deployment.

### Linux worktree follow-up

- Re-ran the worktree snapshot suite in Ubuntu with the same frozen dependencies:
  **14 passed, zero skipped**, including the four previously skipped on Windows.
  The package install was confined to a temporary environment; the test itself ran
  with offline dependency resolution. Together with the Windows PostgreSQL suite,
  all 277 API tests have passed at least once. The end-to-end browser/operator
  publication sequence remains a separate gate.

### Browser indexing and recovery follow-up

- Chromium at 390px used the actual Workspace, loopback FastAPI, worker and a fresh
  migrated PostgreSQL database. Only Git source transport was a controlled fixture.
- The UI showed queued and fetching while the first snapshot and its source remained
  usable. A controlled read failure preserved the same revision. The next re-index
  completed as unchanged; the following one published the new revision only after
  the worker finished. Both historical and new source contents were verified through
  the API. Browser network and mutation guards rejected unrelated calls.
- Reproduce using `apps/web/tests/field_guide_index_browser.py` against a new disposable
  database named `understood_dot_browser_*`, with both source-sharing gates disabled.
  This closes the browser/API lifecycle check for the fixture-backed repository path.
  The Linux safe local worktree tests passed separately; no production import, provider
  request, or learner session was claimed.

### One-request synthetic export pilot

- Exactly one authorized Groq dispatch: the frozen `dispatch-handoff` packet
  (`d04fdcde63fed2867cf3d6ec0e296244ae3e6c1dbb6399420af33781efd8cc9f`).
  The offline preflight checked all three synthetic excerpts. The exact match guard
  excluded the grading rubric, repository source, retries, fallback, and Codex.
- Requested `openai/gpt-oss-120b`; HTTP 200, finish `stop`, schema-valid with three
  cited claims. 1,199 input and 555 output tokens (328 reasoning); 9.189 s end to end.
  The served model identity was not captured independently.
- Source check: `api/export.py:1–3` queues a pending job and returns the ID;
  `workers/export.py:1–6` takes pending work, builds, stores, and marks it finished;
  `api/download.py:1–4` returns a location only for a finished job. All three core
  facts are supported. The snippets do not establish the wiring of a browser button
  or the scheduling/repetition of the worker. The answer did not claim a real job ran.
- No teaching block, visual or prediction was returned. This is useful evidence for
  the core explanation, not a pass for live interactive authoring. A prediction is
  optional on this benchmark. With no generated interaction there is nothing to
  replay in the browser. Keep the live exercise box open; no further calls authorized.

### Explicit practice intent, offline only

- The export trial was a valid explanation check, but its question made practice
  optional. Added a separate internal opt-in for an explicit practice request.
  It prioritizes one cited two-case prediction in the same response, preserves
  the explanation, and tells the model to abstain if the source cannot support
  both outcomes. No retry, extra call, production hook, or provider default change.
- The pilot now distinguishes a returned exercise that passes validation from one
  rejected by the validator or not returned. Those are structural diagnostics,
  not proof that a model's examples are semantically correct.
- Froze the disjoint synthetic `renewal-practice` case
  (`694e0199911270805617f6fd3cc56b8bdffd6c2049638f1b3014d478d6cec4d3`):
  both learners' sample loans remain active, and only the hold changes. Mocked
  Groq and ChatGPT serializers agree on the request and exclude the rubric. Tests
  cover a valid exercise, invalid reference, omission, ordinary opt-out, and
  abstaining on an unknown runtime outcome. This does not establish live success.
- Reproduce packet preflight with
  `python benchmarks/teaching_holdout/prepare.py renewal-practice`. Do not dispatch
  without a new scope. No Codex, external inference, or source-sharing changes.
- API regression with a disposable PostgreSQL database: 281 passed, with four Linux-only worktree checks skipped.

### Explicit practice: one live synthetic request

- Exactly one approved Groq call for `renewal-practice` at the frozen packet hash
  `694e0199911270805617f6fd3cc56b8bdffd6c2049638f1b3014d478d6cec4d3`.
  Guarded preflight matched the single two-line synthetic excerpt and question.
  No repository source, retries, other providers, Codex, or configuration changes.
- Requested `openai/gpt-oss-120b`. HTTP 200 and finish `stop`, but the application
  reported `schema_invalid` and fell back to the cited excerpt. No accepted generated
  explanation, no exercise to replay; explicit practice remains default-off.
- 1,084 input tokens (768 cached), 639 output (511 reasoning), 2.648 s adapter wall
  time. HTTP success alone is not a teaching pass. No raw invalid response was
  retained by this harness, so the exact offending field is unknown.

### Redacted format diagnostics and UI/UX handoff

- Invalid generated-answer schemas now record up to five known field paths and
  error types. Unknown keys and array positions are masked; response values,
  error messages, Pydantic context and raw provider output are not retained by
  this path. The answer still falls back to the available source with no retry.
- Focused API regression: 63 passed, 1 database-gated skip; Ruff passed. No
  provider or Codex calls. This does not recover the old invalid reply.
- Prepared [the Terra Medium UI/UX handoff](docs/UNDERSTOOD_UIUX_HANDOFF.md).
  A model can be selected explicitly, but the checked launch commands do not
  expose a hard inference quota. No Codex task was dispatched.

### 2026-12-09: Phone learning journey (offline fixture)

Cloud Chromium passed the Workspace flow from the engineering briefing to a saved sourced explanation, optional prediction, both outcomes with feedback, a depth change, and the pinned file at line 28. Checked touch, keyboard, focus, and horizontal overflow at widths of 320 and 390 pixels. API responses use a fixed fixture; no model, provider, or external requests. This covers one Workspace path, not a new import, AI-authored practice, or a learner usability trial.

### 2026-12-09: Haqdaar first-lesson acceptance

A fresh mobile browser replay of the actual indexed Haqdaar snapshot f0a3069e failed the beginner acceptance test: Today had the correct README summary, but the walkthrough repeated it, then presented route inventory without connecting the user's application to a review.

First correction: use an explicitly ordered README workflow, cite its pinned line, and label it as documentation, not runtime behavior. Move indexed routes out of the lesson steps. When no documented path qualifies, do not present routes as a substitute lesson. The extractor does not send extra excerpts to a provider.

Nine focused API tests, lint and the web production build passed. Cloud Chromium replayed the actual index response plus the walkthrough extracted from the pinned README and reached application, document checks, policy evaluation and officer review. This was a recorded-response browser replay, not a fresh import or runtime case. The walkthrough still repeats unexplained domain terms and does not verify individual handoffs against implementation. Beginner acceptance remains open; do not resume visual polish or claim learning success on this evidence.

### 2026-12-09: Bounded ChatGPT Haqdaar investigation

Live verdict: **fail for beginner teaching; 0/7 implementation anchors and no usable lesson.** Pinned indexed Haqdaar revision f0a3069e; scoped in-memory source copy, no README, no answer key, no external embeddings. The connected ChatGPT-plan adapter served gpt-6.1-terra (requested Medium), HTTP 200 on all four of five permitted inference dispatches. No retries, fallback, publication, or configuration changes. Provider totals: 2,990 input and 779 output tokens including 49 reasoning tokens; 26.604 seconds end to end. The provider did not expose usable cache or allowance data for this comparison.

The first action selected semantic search even though no embedder was supplied. Path listing then led to one batch of three frontend file reads starting at line 1. The citable ranges were ApplyWizard.tsx:1–3, CaseStatusPage.tsx:1–7 and CasesPage.tsx:1–17, mostly imports and a header comment. No backend, processing, or decision evidence was read. The local estimated input budget forced finalization at 4,252 estimated input tokens with terminal status partial. The answer accurately abstained and did not confuse tracking with approval. That is not proof that the teaching feature works.

Do not repeat unchanged. Advertise only available tools, use local keyword/symbol search to return matching lines with usable context, and avoid spending model calls on directory enumeration. Rehearse the same seven anchors offline without the answer key before asking for new live usage.

### 2026-12-09: Offline correction to the failed live investigation

Investigation no longer advertises semantic search when embeddings are disabled, and a request for that disabled action is rejected before dispatch. Local case-insensitive fragment search supports a path prefix and returns the matching line with surrounding code on a shared budget. Forced finalization now charges the final prompt rather than the discarded exploration prompt.

Ruff passed and the investigation suite passed 15/15. On the same read-only, pinned Haqdaar index, seven scripted keyword queries against code paths found 7/7 target references, without the README, embeddings or model calls. The queries were chosen by a human; this is retrieval regression evidence, not a live quality score or proof of blind discovery. No new inference usage or deployment.
