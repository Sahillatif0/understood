# Real-world teaching integration review

This extends the V4 application at `ebaf543`. The prior live pilot, its frozen inputs and the six reserved Milestone 9 requests are unchanged.

## Design and evidence

- The question contract keeps implementation claims and explicit uncertainty separate. A recorded uncited sentence beginning “The evidence does not establish” can be retained as a limitation. It cannot be referenced as a teaching step. Positive claims still require citation IDs belonging to the exact supplied pack. The existing top-level limitation also supports a useful next check. Membership is a structural check. A source reviewer still checks entailment.
- Deterministic discovery recognizes a literal inline form submit handler that calls a named relative import with an indexed async export in a module marked `use server`. It attaches the exact client and server ranges and marks the declared connection separately from runtime outcomes. Tests decline ordinary helpers, type-only imports, shadowed bindings, commented calls and non-form events. Dynamic dispatch, alias imports, general navigation and arbitrary stateful components are outside the rule.
- The existing project endpoint accepts an explicit `POST ?propose=true`. It sends a bounded selection of existing project excerpts, indexed symbols and relationships. Conditional list rendering keeps the linked operation in its excerpt where the source bound permits it. The optional generator returns purpose and at most four proposals with workflow, teaching subject, implementation references and limitations. Invalid IDs and symbols outside the cited evidence are rejected. The output remains separate from deterministic capabilities and is labeled for source review.
- Question output can include a short restatement, a guided reading sequence, a decision or comparison, an annotated-source sequence, an illustrative analogy, or an allowlisted generic experiment. Interactive steps only reference existing grounded claims. Samples use the existing fixed state transitions, with optional feedback. The interface labels illustrations and static inferences. It never executes model-authored code. Technical routes and the full citation response remain available.
- Discovery reuses the existing persisted learning cache and request ledger, keyed by revision, evidence, fact hash, provider, model, prompt and schema. GET requests only read this cache. The proposed pack is capped at 12 excerpts and 7,000 evidence bytes before existing request-budget validation. Depth, reading-step and experiment state remain in the loaded UI, so those interactions perform no retrieval or inference. A separately submitted question retains the existing question endpoint generation behavior.

## Offline replay

The replay serves the pinned Git revisions in an isolated PostgreSQL schema with external source sharing off. It remaps recorded citation IDs only when the retrieved path, line range and full text match the original pilot excerpt. It reuses the recorded answer claims. Teaching-block selection and the portfolio proposal are explicitly mocked. An in-process mock replaces provider calls. The mock cannot forward to a provider.

```powershell
$env:PYTHONPATH = (Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_teaching_replay.py --port 18011 --repo MyPortfolio 'E:/Coding/Github Projects/MyPortfolio' 010aa3ac --repo TuraVil 'E:/Coding/Github Projects/turavil' 6e797542 --repo Understood 'E:/Coding/Github Projects/understood' c836bef
```

From `apps/web`, build with `UNDERSTOOD_API_ORIGIN=http://127.0.0.1:18011` and `node node_modules/next/dist/bin/next build --webpack`. Start `pnpm run start --port 13023`. From the root run `python apps/web/tests/v4_teaching_replay_browser.py`. The replay needs the original locally ignored pilot records from `test-results/v4/real-world/live-pilot/`.

## Observed results

| Repository             | Replay result                                                                                                                                                                                                                                                                                                                                                                                                      |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| MyPortfolio `010aa3ac` | The original answer passed validation with its missing-evidence statement separated from implementation claims. Deterministic discovery remained empty. The mock proposed the project link behavior from `src/components/ProjectIndex.tsx:28–53`, with `ProjectIndex` in the indexed references. Chromium displayed it separately with its review label and source. An unchanged GET reported zero model requests. |
| TuraVil `6e797542`     | Deterministic discovery went from zero capabilities to one form submission capability with client and server ranges. Chromium stepped through the mocked story and decision blocks using recorded answer claims, including at 390 px with reduced motion. A Technical citation opened the action's source. The inbox-delivery question remained unresolved.                                                        |
| Understood `c836bef`   | Chromium displayed the recorded library analogy with a separately labeled generic queue experiment. An alternative answer used annotated source to explore the import flow. The visual controls operated without additional question requests.                                                                                                                                                                     |

All six recorded answers passed validation with revision-correct citation remapping. The Chromium check exercised keyboard navigation, depth switching, steps, experiments, exact source opening and mobile overflow. Interactive teaching controls issued zero POST requests. The replay used zero live inference and zero remote embedding requests. The focused API suite passed 68 tests with one PostgreSQL-dependent unit check skipped. Ruff, focused Biome checks and the production Webpack build with TypeScript passed.

Local artifacts are in `test-results/v4/real-world/teaching-integration/`. `responses.json` records the replay responses. Screenshots include `portfolio-proposal.png`, `turavil-discovery.png`, `turavil-decision-390.png`, `turavil-technical-source.png`, `import-analogy.png` and `import-alternative.png`.

The browser results verify application rendering and deterministic interactions. They leave model selection and composition of the new blocks, semantic accuracy of fresh proposals, end-to-end generation latency and educational effectiveness open. The Next.js rule covers the explicit form-to-action connection and leaves broader frontend discovery and runtime behavior unresolved. The separate proposal request uses the existing budget. Comparative latency and token savings remain unmeasured.

Implementation checkpoints are `3eca040`, `545a0aa`, `ccb62ef` and `1437b0b`.

## Proposed follow-up live evaluation

Use a separate authorization for at most **four new physical ChatGPT Responses requests**, the configured `gpt-6.1-terra` model, zero retries and zero remote embeddings. Review the outbound excerpts and verify repository consent before sending anything. Never use the remaining Milestone 9 requests for this evaluation.

1. MyPortfolio (`010aa3ac`). Invoke `POST /intelligence/project?propose=true`. Expect at least one useful proposal tied to current implementation, with source-grounded purpose, conditional links and no invented backend. Verify the cached GET records zero requests.
2. TuraVil (`6e797542`). Ask the frozen inquiry-flow question from case 2. Verify that any visual sequence accurately reflects the browser, guard order, configuration and provider request. Check that the provider's acceptance stays distinct from inbox delivery.
3. Understood (`c836bef`). Ask the frozen alternative-explanation question from case 4. Check that its format changes the teaching approach while preserving the API, job and worker distinctions. No particular experiment is required.
4. TuraVil. Ask the frozen unanswerable inbox question from case 6. Expect the runtime claim to remain unresolved, with an actionable next check if available.

For each case review source entailment and the clarity of the first sentence, the alignment of visuals with the source, use of appropriate uncertainty and rendering. Count physical requests and record actual model identity, tokens and latency. Stop on the first provider failure. These checks do not measure human learning. Independent acceptance and the outstanding M8/M9 release gates remain open.
