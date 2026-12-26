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
