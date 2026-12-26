# Understood learning gaps and delivery plan

## Product goal

After studying a change, a developer should be able to explain what happens, cite the implementation, predict an outcome, and recognize when an update invalidates that explanation. The first journey to measure is **Ask → inspect source → answer a question → get feedback → revisit**.

This is a code and workflow audit. The priorities are engineering judgments. They are not findings from interviews or measured user drop-off. Each row describes the original gap and a check for closing it. Delivery notes below distinguish completed work from planned work.

## First release

| Priority | Observed gap | Change | Acceptance check |
| --- | --- | --- | --- |
| P0 | Ask builds example questions from entries but sends only their text. A common route such as GET /health can match several files. | Carry the indexed path and handler line into retrieval as a preference. Retain whole-project search and let the learner clear the preference. | Clicking a suggestion makes no request. Submitting it promotes the matching implementation. Editing it into a new question clears the hint. |
| P0 | Matching a screen label can produce links and a page without identifying what is actually executed. | Distinguish navigation, page rendering, data fetches and verified call edges. Represent duplicate routes separately. | For Campus-Rides, both ride destinations have independent evidence. A missing edge is described as unknown. |
| P0 | A valid citation ID proves the excerpt exists. It does not prove the claim follows from it. | Add a holdout set with expected facts, contrary examples and unanswerable questions. Check numeric predicates, method names and paths deterministically where possible. | Measure answer correctness and abstentions separately. Reject a claim that contradicts a known predicate even when its citation exists. |
| P0 | A saved answer is a bookmark. Reading it reveals little about what the learner remembers. | Offer a short graded question on the selected citation. Reuse local assessment generation and the normal attempt endpoint. | The exercise overlaps the cited lines of the same file and snapshot. Grading requires an explicit submission and records progress once. Unsupported code gets an honest explanation. |
| P0 | A wrong answer can leave the learner looking for the relevant code. | Show the explanation and a direct link to the assessed lines. Retain the question and draft behind the source view. | Inspecting the correction returns to the same exercise. A retry after a network error cannot duplicate the attempt. |
| P0 | Hosted answers depend on model availability and rate limits. | Keep free-tier routing explicit, preserve cached answers and provide local evidence when generation fails. Distinguish unavailable models, blocked sharing and weak evidence. | Simulate a quota error, denied sharing and malformed citations. Verify that no paid fallback or cross-provider disclosure occurs. |

## Next releases

| Priority | Gap | Change | Acceptance check |
| --- | --- | --- | --- |
| P1 | Graph search can miss a paraphrase or an exact identifier outside the ranked pool. | Benchmark exact symbols, paths, natural-language paraphrases and multi-file questions. Compare keyword, graph and optional embedding retrieval on the same set. | Report the fraction with a correct source in the first five matches and changes in latency. Keep hosted embeddings opt-in. |
| P1 | A follow-up can carry a file preference without the earlier question's meaning. | Resolve short follow-ups against a bounded prior question and inspected location. Show what context is attached and offer a clear action. | “What if that fails?” follows the last discussed call. A new topic, different revision or cleared context never inherits the old hint. |
| P1 | An explanation can be too dense for beginners or too shallow for maintainers. | Give the simple view an outcome and example, detailed view the sequence, and technical view the branches, side effects and failure cases. | Compare the three depths on one function. Core facts and citations stay consistent. |
| P1 | Call traces and diagrams can be hard to connect to a specific answer. | Add a compact, optional step-by-step trace from cited calls. Label inferred edges and link every step to source. | A learner can inspect caller and callee and return without losing their place. Unsupported flows have no fabricated diagram. |
| P1 | Practice coverage depends on the language and available exercise templates. | Expand deterministic questions for guards, boundary values, permissions, asynchronous errors and data transformations. | A fixture for each supported pattern has one defensible answer, an explanation and positive and negative cases. |
| P1 | Progress, recent mistakes and tracked changes are separate destinations. | Rank one next action using a changed rule, an overdue review or a recent wrong answer. Explain the recommendation and allow dismissal. | Test a new user, a returning learner, a learner with a mistake and one with an outdated lesson. No cross-project recommendations. |
| P1 | Saved lessons remain tied to old snapshots. A user can miss relevant changes. | Show when a citation changed and offer an old-versus-new comparison. Preserve original evidence and let the learner review the replacement. | An unrelated edit leaves the lesson alone. A changed condition prompts review. Deleted or renamed files never silently point to different code. |
| P2 | A new user must discover what to ask and why practice matters. | Offer one guided flow based on a real project entry point, with a short explanation and a prediction. | A first-time user can complete a useful learning cycle without knowing a file name or configuring a paid service. |
| P2 | Quiz completion is a weak proxy for independent understanding. | Ask learners to explain a flow in their own words and compare it against a cited rubric. Keep self-assessment distinct from graded evidence. | The rubric identifies a missing step and its evidence. Reading an explanation alone never increases mastery. |
| P2 | The product has limited evidence about whether people retain knowledge. | Run a small usability study with beginners and experienced developers. Repeat a comparable task after a delay. | Report time to a supported answer, source inspection, first-attempt accuracy, later recall and confusing steps. Keep project code out of analytics. |

## Validation and rollout

1. Exercise a deterministic fixture for every new path, including empty results, stale revisions and a failed request.
2. Verify that search preferences never override explicit file filters. Keep assessment generation and grading independent of hosted providers.
3. Test phone and desktop with keyboard navigation. Keep practice collapsed until requested. Verify draft preservation and repeated submission behavior.
4. Run targeted API tests, web unit tests, TypeScript, the production build and the affected browser journeys. Use disposable attempts for integration testing.
5. Compare against the same questions after each retrieval change. A passing browser test establishes workflow behavior, not factual accuracy or learning effectiveness.

## Review findings and delivery order (2026-12-26)

This review follows the learner from import to recall. Findings below come from code inspection. Reproduction checks are proposed unless marked verified. The earlier tables describe the product backlog. These findings change the order of work.

| Order | Where the journey breaks | Recommended change and regression check |
| --- | --- | --- |
| 1. Ask | `apps/web/app/ask-starters.tsx` keeps labels but loses entry locations. `apps/api/app/retrieval/search.py` can also drop the preferred excerpt when another file with the same content hash ranks first. | Pass the handler or definition as a removable preference. Test the submitted payload and edits. Separately test identical implementations in two files and retain the requested provenance when deduplicating. |
| 2. Refresh | Ingestion records a self-comparison on unchanged refresh. `apps/api/app/experience/routes.py::_development` uses the last successful job, so an idle refresh can hide what changed. | Keep the job status accurate but compare against the previous distinct publication. For A → B → B show A → B. For A → B → A → A show B → A. Respect an explicit baseline. |
| 3. Progress | `apps/api/app/mastery/evidence.py` selects attempts across the workspace. `apps/web/app/learn-home-progress.tsx` presents due topics within a project. A shared concept can be familiar without the learner having studied its implementation here. | Distinguish transferable knowledge from project practice. With attempts only in A, B may show prior familiarity but must not imply its own code has been practiced. Check historical snapshots too. |
| 4. Assessment | `apps/api/app/assessments/routes.py` creates new assessment IDs. Mastery uses those IDs to count distinct exercises. Repeating an identical generated item can look like broader understanding. | Keep separate attempt records but compare stable question identity across regenerations. Reorder choices and repeat after 48 hours. Count one distinct exercise until a genuinely different problem is solved. |
| 5. Search coverage | `apps/api/app/retrieval/index.py::embed_snapshot` defaults to 512 chunks per run. The ingestion worker calls it after publication. A successful import can leave later files without embeddings. Free Ask intentionally skips embeddings, so this affects semantic search separately. | Show indexed versus embedded coverage and the stopping reason. Offer explicit resume with fresh permission and quota checks. Test 513 unique chunks, interrupted batches, revoked consent and reuse of prior work without publishing another version. |
| 6. Answer quality | `apps/api/app/retrieval/hosted_ask.py` checks citation syntax and membership. A true source ID can accompany a false statement. | Before expanding quizzes, test opposite predicates, duplicate handlers and insufficient evidence. Score retrieval, factual support and abstention separately. Never derive graded truth solely from generated prose. |
| 7. Continuity | `apps/web/app/codebase-qa.tsx` keeps up to 30 saved answers per project in browser storage. The original snapshot is preserved, but saving alone supplies no evidence of recall. | Connect one cited span to a supported assessment. Return to the same answer after feedback. Explain browser-only storage and distinguish unavailable historical evidence from a changed rule. |
| 8. Release confidence | The browser job in `.github/workflows/ci.yml` selects seven scripts. The separate local learning journey script is untracked and cannot protect a clean checkout. | Review that script before adoption. Add a deterministic CI journey for a fresh learner, a wrong prediction, source inspection, delayed review and a changed snapshot. Keep hosted requests mocked. |

Start with source selection because each downstream explanation and exercise depends on it. Fix comparison and evidence accounting before using them to recommend a next lesson. Evaluate the resulting journey on an unfamiliar project before claiming better retention.

### Delivery notes

The tables above record the original findings. The following notes describe what shipped locally and the limits of the checks.

| Area | Implemented | Limits |
| --- | --- | --- |
| Retrieval | Preferred source survives duplicate text. Exact paths and identifiers can enter the candidate set outside the first 40 hits. Short follow-ups display the prior question with a clearable preference. | The previous question is limited to 240 characters and the same revision and answer mode. Topic detection uses wording and may miss ambiguous follow-ups. |
| Explanations | Local screen answers separate navigation links, page exports and visible fetch calls. The existing expandable call trace links cited endpoints and labels inferred calls. Hosted prompts give distinct depth instructions. | A static call does not establish execution. The screen resolver follows up to two literal destinations for supported Next.js pages. Dynamic routing and indirect data access may remain unknown. |
| Factual support | Checked examples cover numeric constants, boundary operators, explicit paths, named calls and abstention. Invalid answers fall back to evidence. Missing providers and blocked project sharing receive different guidance. | These are narrow contradiction checks. A claim can pass while still being wrong. Provider replies in the holdout are simulated. |
| Practice | Suggested questions lead to source inspection, an optional self-check and an overlapping exercise. Grading retries reuse the same key. Predictions include comparisons, roles and string operations. Explanation exercises cover failures at await sites. | Practice is template-based. Unsupported excerpts offer self-review. The checklist relies on the learner's judgment. |
| Progress | Project attempts drive project recommendations and review dates. Workspace summaries remain labeled separately. Stable question identity resists choice reshuffling. Changes, due reviews and recent mistakes inform the dismissible recommendation. | Identical prompts at different source locations may still be distinct. A delayed repeat measures recall of that exercise. Transfer to another task requires separate evaluation. |
| Updates | Unchanged refreshes preserve the last distinct comparison. Returning to an earlier snapshot restores active practice. Saved lessons compare original spans to the latest snapshot and flag missing files. | The comparison skips unchanged and uniquely relocated text in the same file. It does not infer renames or prove that a changed line alters behavior. |
| Indexing | Settings reports semantic coverage and offers a confirmed batch of up to 16 missing sections. Tests cover 513 unique sections, a provider interruption, a provider change and revoked consent. | Account balance and remote quotas are provider-controlled. No live requests were made for this review. |
| Regression coverage | CI now includes the existing learning journey and saved-session scripts. Browser fixtures cover source inspection, retry, draft preservation, changed evidence and missing versions. PostgreSQL tests exercise publication order and delayed recall separately. | Local browser checks use simulated API responses. Remote CI has not run on these local commits. |

### Retrieval baseline

Run `python -m pytest -s tests/test_retrieval.py -k postgres` in the API environment with a migrated test database and `UNDERSTOOD_TEST_DATABASE=1`. Each case requires all expected paths in the first five results. The four cases use a symbol, a path, a paraphrase and a cross-file call. A local run measured the following means.

| Mode | Complete cases | Mean time per query |
| --- | --- | --- |
| Keyword | 2/4 | 11.54 ms |
| Graph | 4/4 | 29.85 ms |
| Hybrid with fixture vectors | 4/4 | 32.18 ms |

Graph and hybrid search retry empty lexical results with a small set of related programming terms. Hybrid search also follows graph edges for explicit call questions. Both modes previously matched three cases. The expansion adds local query time and can introduce irrelevant matches. This small regression fixture cannot estimate real provider latency or general search accuracy.

The hosted answer checks now reject a direct claim that a scheduler starts when the only cited operation is removing a job from a list. Recognizing a resource name in a citation still cannot establish that the action occurred.

### Follow-up review (2026-12-27)

- Ask now traces calls from the inspected lines even when the follow-up has no matching keywords. Short follow-ups can include the original question and two recent questions within a shared 240-character budget. The composer shows the text that will be included. Saving a lesson retains that context. Continuing it requires the same snapshot and an empty draft.
- The call explorer follows up to four levels and twelve resolved call sites on demand. It stays local and marks inferred relationships. Levels show graph distance. Branch order, runtime values, external calls and concurrent execution remain unknown.
- Comparison practice uses the selected wrong answer to explain a specific mistake. Trying another input requires a fresh, ungraded prediction. Debug exercises ask which input would expose a changed cutoff or string literal. These checks do not execute repository code.
- Direct claims that reverse recognizable operations such as starting and stopping a scheduler are rejected. This check cannot establish semantic correctness for arbitrary claims.

### Real-project retrieval check

From the API environment, put the API directory on the Python module path and run
`python ../../benchmarks/humanize_retrieval.py VERSION_ID` against an indexed
`python-humanize/humanize` snapshot. The local run used commit
`4816b4628454a575df508c6b4e2eecd6fe47803b`. Each of the 15 questions requires
both the expected implementation path and symbol. No embedding or chat provider is used.

| Mode | First result before and after | Top five before | Top five after |
| --- | --- | --- | --- |
| Keyword | 10/15 | 12/15 | 14/15 |
| Graph | 10/15 | 13/15 | 15/15 |

Ranking now favors distinctive numeric examples and can pair a highly ranked
test with a same-language definition based on its name. A name match alone
does not establish a call. The same questions informed the fixes, so these
results measure regression coverage. They do not estimate general accuracy,
answer quality or learning outcomes.

### Remaining learner study

Recruit consenting beginners and experienced developers. Give each a fresh copy of the booking demo. Ask them to explain the cutoff, locate its source and predict a boundary case before opening the solution. After at least 24 hours, test an unseen booking time and a changed revision. Record time to first supported answer, source inspection, first-attempt correctness, delayed correctness and points of confusion. Report task counts and outcomes separately by experience level. Keep source, prompts and personal notes out of the results. No participant data has been collected.
