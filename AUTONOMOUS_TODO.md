# Understood · project to-do

**Goal:** You built it. Now understand it. Turn a learner's own software into an interactive textbook, not a chat transcript or a catalog of stock tutorials. A personal alpha and a public release are separate milestones.

[Verified results and handoff](AUTONOMOUS_PROGRESS.md). Checked boxes are bounded claims, not evidence of a shipped product.

## 1. Unblock and verify live teaching

- [x] Inspect actual repository state and isolate work on `dot/understood-autonomous`; preserve main and the existing working tree.
- [x] Reproduce and classify the citation failures from `ff86cab`. Keep provider failures, parser compliance, reference validity, and source support separate.
- [x] Replace ambiguous positional references in the opt-in request with distinct excerpt keys beside the evidence; reject invented references, never remap guessed ones.
- [x] Verify a live explanation on the pinned MyPortfolio regression. The follow-up cited both the data and the actual rendering code; keep the browser-tab wording caveat in the evidence log.
- [x] Verify saved-lesson reopening with zero additional provider requests and test desktop/mobile depth switching on that lesson.
- [x] Build and test a hand-authored two-case prediction interaction and source callback. This proves the renderer in a fixture, not AI authorship or full source navigation.
- [x] Reproduce the saved MyPortfolio citation jump in the Workspace and verify the exact file, line, and pinned revision. Test focus and scroll on touch and keyboard.
- [x] Prepare and test a one-request explicit practice mode and a separate frozen synthetic prompt. No production rollout.
- [ ] Verify an AI-authored exercise end to end. Compare both outcomes and all clauses against the cited implementation, then test feedback, branches, source navigation, mobile layout, keyboard, reduced motion and caching.
- [x] Confirm a failed illustration, invalid exercise or other rejected enrichment does not discard an independently valid explanation. Continue to reject unsupported essential claims and clearly label provider failures or extractive fallbacks.

## 2. Generalize across projects, questions and learners

- [x] Verify offline that a prediction is optional and that abstention works in synthetic TypeScript, Python and Rust cases. These doubles do not measure model quality.
- [x] Freeze held-out questions before running providers. Reuse the existing cross-project pilot; cover a project overview, feature trace, individual implementation, failure diagnosis, historical comparison, and an unanswerable runtime premise.
- [ ] Start with pinned cases from Field Notes, MyPortfolio, TuraVil, Understood, Workshop Ledger and Lantern Library where relevant. Add unfamiliar repositories unseen during iteration; don't change product rules to fit one fixture.
- [x] Verify offline that both provider adapters receive the same synthetic evidence, question and instructions, with the grading rubric withheld.
- [ ] Compare the existing Groq and ChatGPT paths against the same applicable source, question and rubric when a comparison is justified. Keep provider failures distinct from poor teaching. Do not enable automatic fallback.
- [ ] Grade every key claim against its cited lines. Separately grade usefulness, plain-language opening, handling of uncertainty, source navigation and adaptation when the learner is confused.
- [ ] Test the same subject across Simple, Detailed and Technical without changing the facts, revision, learning position or interaction state. Cover all three scales: whole project, feature and specific implementation.
- [ ] Keep architecture graphs, dependencies, traces, source, history and uncertainty immediately available for experienced users. Close the outstanding M8/M9 acceptance items and account for skipped tests.

- [x] Verify browser indexing failure, retry and publication with the real API, worker and database using fixture source. Verify disabled autoplay and synchronized manual steps under reduced motion.

## 3. Raise teaching and design quality

- [ ] Give each learning screen one clear next action. Start with the short explanation; reveal practice, source and technical depth on demand, without hiding them from experienced users.
- [ ] Audit the whole flow on a phone: overview → first explanation → practice → feedback → source. Measure overflow, distractions, number of decisions per screen, and whether a beginner can tell what to do next.
- [ ] Check information load with real learners instead of grading only visual polish; ask where they felt lost or overwhelmed and remove low-value UI before adding more.

- [ ] Establish intuition before terminology. Prefer short examples and annotated source over long paragraphs, repetitive cards, generic diagrams and excessive choices.
- [ ] Choose the format for the question: concise explanation, named visual walkthrough, meaningful analogy, interactive experiment, or a clear evidence gap. Do not force an experiment onto every answer.
- [ ] Use behavior-specific illustrations, interactive predictions and feedback that explain cause and effect. Show what AI authored, what the renderer produced, and what remains unverified.
- [ ] Render programmatic SVG/React illustrations first. Keep optional image generation behind user configuration and separate consent; never make paid images necessary.
- [ ] Preserve the Engineering Field Guide identity: forest navigation, parchment, editorial type, crafted visual language and mascot where appropriate.
- [ ] Independently review what shipped in desktop and mobile, including state preservation, meaningful motion, keyboard affordances and accessibility. Use screenshots for important visual changes and replay the actual interactions.

## 4. Reliability, privacy, cost and execution guardrails

- [ ] Keep exact revision references, snapshot integrity, user isolation, scoped repository sharing, provider-specific cache keys, resource limits and safe declarative interactions in regression coverage. Never execute generated code.
- [ ] Distinguish static source behavior from actual deployment, delivery or runtime results. Never invent intent, citations, security guarantees or learning outcomes.
- [ ] Pick the cheapest capable execution: deterministic tools first; Luna Low for routine documentation/formatting, Luna Medium for straightforward tests and edits, Terra Medium for normal development and reviews, Sol Medium for hard or creative work, Sol High only when justified. Don't claim a model assignment or savings without evidence. Measure the 30% efficiency target where practical, per correct outcome.
- [ ] Read only relevant sources. Run focused tests while editing and broader checks at meaningful checkpoints. Minimize redundant agents and analysis; don't interfere with an active Codex session.
- [ ] Review and freeze the exact authorized source before each live run. Count physical dispatches, avoid hidden retries, fallbacks, embedding requests, paid images and purchases, and restore sharing consent. Keep production defaults unchanged unless separately approved.
- [x] Account for two scoped new Groq requests on the pinned MyPortfolio windows. No retries; seven reserved pilot slots untouched.
- [ ] Obtain specific approval before any further live request, new source sharing, provider or cost. Do not spend additional requests just because a prior budget mentioned a maximum.
- [ ] Log the evidence, actual metrics, remaining work and next decision in [the handoff](AUTONOMOUS_PROGRESS.md). Commit narrowly on the dedicated branch. No merge, force push, data loss or public deployment without permission. Keep progress reports concise and factual.

## 5. Decide alpha, then public release

- [x] Prepare the supervised learner script, scorecard, and measurable alpha gates. See [the offline pilot](docs/ALPHA_PILOT.md).

- [ ] Show that someone can import a real repo, discover useful subjects, ask naturally, and receive reliable source-backed explanations without manually preparing each project.
- [ ] Run a supervised pilot with beginners and experienced developers. Check that learners can explain a rule in their own words, predict fresh cases and locate the code behind their answer; track whether they can reconsider a misconception without being led.
- [ ] Set and meet alpha gates for grounding, usability, generalization, recovery, reliability and privacy. Document limitations and do not claim public readiness from an alpha pass.
- [ ] Before public release, validate stability and cost across a broader set of real repositories and learners, close remaining safety/quality gaps, and obtain explicit deployment approval.
