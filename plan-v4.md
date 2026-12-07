# Understood V4 — Adaptive Teaching & Engineering Workspace

**Product promise:** You built it. Now understand it.

**Status:** Batch A is verified offline. Batch B adds a revised evidence-backed lesson, fixed interactive examples and a contextual teacher. Live model-assisted quality, broader learning-history adaptation, independent acceptance, Batch C and earlier release gates remain open. See the [Batch B review runbook](apps/web/tests/V4_BATCH_B_REVIEW.md).

## 1. Product vision

Understood is a personal software teacher and a serious engineering workspace for the same project. It helps people understand software they built themselves, inherited, or created using AI coding tools. A non-technical founder can learn what the app does and how a feature works. A student can explain the implementation in a viva. A junior developer can learn patterns and make informed modifications. An experienced engineer can inspect source, architecture, relationships, traces and revision history directly.

The product is **simple to enter, deep when requested**. Do not build separate beginner and expert products. Guided learning and technical exploration are complementary presentations of one repository intelligence system.

### Non-negotiable principles

- Start with the user's question or visible application behavior, not parser vocabulary, file lists or raw symbol names.
- Teach through explanations, analogies, visual journeys and experiments; do not merely rewrite technical documentation in simpler words.
- Preserve technical capabilities, evidence, exact source, graph navigation, historical comparisons and inspector access. Experts must not be forced through onboarding, lessons or quizzes.
- Offer Simple, Detailed and Technical depth throughout the product. The user can switch at any time without losing their place.
- Ground repository claims in indexed evidence. Never confuse a generic illustration, static resolution, inference or simulated behavior with actual runtime observation.
- Make incomplete evidence visible without overwhelming the learner. Do not invent features, security guarantees, implementation intent or test results.
- Reuse the existing Field Guide art direction, assets, typography, navigation and motion language. This is an experience evolution, not a new brand or generic dashboard redesign.
- Learning is voluntary, non-patronizing and driven by curiosity. Track demonstrated performance, not arbitrary mastery scores.
- Interactions are fast and deterministic wherever possible; no inference request for every click, experiment or cached depth change.

## 2. Baseline and boundaries

The latest reported M9 checkpoint is `c97740f`. Inspect the actual checkout and `ROADMAP.md`, `V3_PROGRESS.md`, `MILESTONE_9.md`, `INTELLIGENCE_EVALUATION.md`, existing API/schema contracts and tests before implementing. The plan describes logical capabilities rather than assumed filenames or a mandatory new storage architecture.

Retain repository scanning, parsers, Fact Layer, Context Compiler, provenance, revisions, capability discovery, existing graphs and walkthroughs, change analysis, question answering, lesson history, caches, provider transport and diagnostics. Extend existing contracts first. Keep experimental TypeScript enrichment gated; do not revive the rejected hybrid retrieval candidate. The last reported held-out line recall was 48.78% and precision 8.19%; V4 must handle incomplete evidence honestly rather than conceal these limits.

M8 is implementation complete and conditionally accepted. Independent indexing lifecycle and reduced-motion verification remain release requirements. M9 implementation is reported complete, but stable tail latency, missing I5 relationship, semantic grounding/answerability, capability/trace quality, lesson usefulness and other documented acceptance gates remain open. Preserve the original frozen live pilot: four physical requests consumed, six reserved, no retries or remote embeddings. Do not spend this budget on V4 development. Any new live evaluation needs explicit separate approval. Do not claim that V4 resolves these gates merely through UI or mocked tests.

## 3. Shared experience model

### 3.1 Two ways to explore, one subject

**Guided learning — Help me understand:** a narrative, plain-language explanation, optional visual demonstration, optional check, follow-up and an invitation to look deeper.

**Technical exploration — Let me investigate:** direct architecture, dependencies, trace, code, diff, provenance, revisions and implementation constraints. Existing direct routes and deep links must continue working.

Guided and technical views share the project, snapshot, subject and selected evidence. Changing view must not change the factual meaning, revision, or selected feature. Keep a visible route to the other view. The user chooses an intent per session or subject, not a permanent skill category.

### 3.2 Three explanation depths

| Dimension | Simple | Detailed | Technical |
|---|---|---|---|
| Language | Everyday words, short explanations | Explain terminology as introduced | Exact engineering terms |
| Structure | Purpose, analogy if useful, important consequence | Components, mechanism, normal and relevant failure paths | Exact symbols, branches, provenance, limits and source |
| Visual | Illustrated story or meaningful interaction | Annotated feature flow or experiment | Existing graph, trace, code or diff |
| Evidence | Available via “Show how we know” | Contextual citations | Full revision-specific source tools |

Default to Simple for new guided sessions; allow user preference and per-subject override. Preserve an existing user's explicit technical preference. On switching, keep the subject and semantic anchor (step/section) where possible. Do not make scroll position preservation override readability. Cached variants switch without network inference; if a variant is missing, indicate this and use an honest bounded fallback or explicitly request generation under existing authorization. No automatic generation merely for selecting a tab.

### 3.3 Example: authentication

**Simple:** A hotel key-card analogy can illustrate a credential allowing someone to return without presenting their password each time. Explain the analogy's limits; do not assert the project uses sessions, JWTs or cookies unless shown by its source.

**Detailed:** Trace the actual credential handling, identification and access checks, introducing authentication versus authorization.

**Technical:** Show the actual indexed handler, middleware, storage or verification code, branches, limitations and historical citations. Do not infer that one user-scoped query guarantees application-wide privacy.

All levels refer to the same established implementation facts. Analogies are explanatory devices, not evidence.

## 4. First five minutes

1. Import or select a repository through existing supported flows. Explain what is indexed and whether source sharing is enabled. Never change permission implicitly.
2. Offer optional intent choices: explain from the beginning, learn implementation, investigate technically. Include Skip and retain a direct technical entry.
3. Once indexed, show what the project appears to do, supported features and explicit gaps. No invented purpose from filenames or README alone; distinguish documented intent from implementation evidence.
4. Offer approachable questions derived from actual capabilities, e.g. “Where does my information go?” only if storage is established. Avoid overwhelming users with raw filenames.
5. Open a useful feature lesson: purpose → how it works → visual demonstration → optional prediction → source or next lesson. Keep each section skimmable; do not force completion.
6. Resume the lesson later at its selected subject/step, or jump directly to another feature.

Handle indexing, empty repos, unsupported languages, failed refresh, and provider unavailable states with helpful bounded explanations. Show the last published snapshot accurately.

## 5. Existing pages, evolved

| Page | Guided experience | Technical experience retained |
|---|---|---|
| Today | Project overview, behavior-first recent changes, one recommended lesson, natural questions, resume learning | Snapshot identity/status, change history, affected components, supporting evidence |
| Understand | Choose a feature by purpose, follow a visual step-by-step story, switch depth, experiment, ask contextual questions | Architecture, graph controls, dependencies, execution traces, source inspector, direct evidence links |
| Changes | What changed, what a user may observe, why it matters, before/after experiment when supported, related lesson | Before/After revisions, diffs, changed symbols, source wrapping, historical citations, evidence |
| Knowledge | Project-specific learning path, concepts introduced in context, optional practice and meaningful feedback | Concept atlas, implementation occurrences, technical exercises, source navigation and history |

Keep existing navigation labels. A new route or panel is justified only by an actual interaction need, not by a desire for a second dashboard. Make technical access discoverable in at most two actions from related guided content. No hidden or degraded functionality, especially graph controls, code wrapping, historical source routing, keyboard focus and reduced motion.

## 6. Teaching experience contract (logical, not a required new database)

Reuse existing artifact schemas and APIs; add the smallest compatible versioned extension. A teaching subject should identify its project, selected published snapshot, capability/change/concept/occurrence ID and evidence references. A change subject includes both revisions. Represent established facts and uncertainty independently of presentation.

Suggested logical fields:

```text
TeachingArtifact
  identity: subject_kind, subject_id, project_id, revision(s), evidence_digest, schema_version
  facts: supported propositions + evidence references + provenance + limitations
  depth_variants: simple | detailed | technical (structured sections referencing facts)
  teaching_strategy: story | annotated_flow | analogy | experiment | comparison | source_exploration
  experience: registered_component, validated_parameters, behavior_basis, evidence_references
  optional_check: prompt, deterministic expected outcome when possible, explanation, concept references
  related_subjects: stable existing capability/change/concept identifiers
  limitations: missing evidence, unavailable variants, unresolved behavior
```

Behavior basis must distinguish source-established model, inferred model, and general educational simulation. A source-derived simulation models bounded behavior, not executed repository code. Unsupported parameters or arbitrary generated executable code are rejected. Prefer pure typed state transitions and allowlisted renderer registry; never execute untrusted repo code or model-generated HTML/JS. Validate identities and permissions server-side, citation membership and revision consistency, known facts and deterministic exercise answers where possible. Citation existence is not semantic entailment; avoid labeling unchecked prose as verified.

Cache identity includes applicable project/user authorization, revision(s), evidence digest, subject, schema and generation configuration. Separate shared source-grounded content from personal preference/history; avoid cross-user leakage. Cache invalidation must preserve historical artifacts for their correct revision while preventing reuse as current content. Do not automatically produce three provider calls for three depths; reuse an existing artifact or generate a bounded structured response when explicitly authorized.

## 7. Interactive teaching laboratory

Build reusable illustrated React/SVG components using existing UI and motion infrastructure. Use a validated configuration registry rather than arbitrary model-generated UIs. Each component needs a purpose, interaction, reset, accessible equivalent, visible explanation and an explicit educational/evidence label. Outcomes should be deterministic and reproducible. No interaction may mutate the actual repository, database, permissions or deployed application.

### Initial six experiences (Batch B)

| Component | Concept | Interaction | Evidence binding |
|---|---|---|---|
| Feature journey | API and component flows | Play, step, inspect, follow conditional branch | Existing trace steps and provenance; do not fake missing steps |
| Input/output | Filtering and transformation | Change sample input; predict output | Known operation/predicate or clearly generic exercise |
| Access control | Identity and authorization | Select mock user and permission | Actual established checks or explicit illustrative rules |
| Storage | Persistence | Save/retrieve mock records; simulate restart | Known storage operations; generic semantics otherwise |
| State/queue | State transitions and jobs | Enqueue, advance worker, trigger simulated failure | Known states and edges; no imaginary retry/recovery policy |
| Before/after | Behavior changes | Toggle revisions and test sample input | Both revision-specific predicates or bounded comparison |

### Extension registry (after initial quality is established)

| Topic | Experience |
|---|---|
| Caching | Cache hit/miss playground with repeat requests and counters |
| React state | Change value and observe a simulated render/state update |
| Recursion | Explore calls and return values with bounded input |
| Import resolution | Ordered roots/candidates, found and unresolved modules |
| Error handling | Simulate failure and compare known handling paths |
| Concurrency | Bounded task scheduling timeline |
| Architecture | Explorable component relationships, using existing graph for deep inspection |

Choose an appropriate strategy, not a simulation for every symbol. A short explanation plus source is better than a misleading animation. Unsupported behaviors remain unknown; generic exercises are labeled and may be linked to an actual occurrence only where appropriate.

## 8. Contextual teacher and learning history

Provide a compact, optional teacher entry on each page. Pip can represent the teacher using existing artwork; do not create a separate mascot system or impose chat as the entire interface.

Context: authorized project/snapshot, subject, active step, relevant source/evidence, current depth, selected concept and permitted learning history. Reuse existing contextual QA. Offer “Explain more simply”, “Different analogy”, “Why is this needed?”, “Let me experiment”, “Show actual code”, “Check my understanding”, and a natural follow-up input. Prefer cached or deterministic actions where possible. Follow-up generation uses current authorization, provider diagnostics, evidence boundaries and existing request controls. Unavailable provider shows an honest alternative rather than fake responses.

Feedback explains why an answer is correct or incorrect and offers another approach. Never force quizzes. Preserve real attempt history and separate Viewed, Practiced, Demonstrated (on the specific exercise), and Due for review using existing semantics where compatible. Avoid global mastery claims from one answer. Recommendations should be explainable and optional. A user can reset or change preference without losing history.

## 9. Continuous learning from changes

Use existing published-snapshot events and change artifacts. On Today/Changes, highlight actual behavior changes and relevant concepts. Prefer a useful single recommended lesson over noisy file-level notifications. Do not claim an AI assistant made a change unless authorship is established. Avoid guessing developer intent. If only structural evidence exists, say what is observed and what remains unknown. Link old/new evidence, guided lesson and technical comparison. Reuse unchanged valid artifacts rather than regenerate on every visit. Keep learning history linked to the version practiced; do not mark an old attempt as proof of a changed behavior.

## 10. Visual and interaction requirements

Preserve the approved Engineering Field Guide: forest sidebar, parchment, organic boundaries, illustrations, editorial hierarchy and existing fox. Do not copy screenshot pixels as functional UI or turn the product into a chatbot/dashboard template. Reorganize only where necessary for the guided-first entry points and progressive disclosure.

Motion communicates behavior: step-by-step data movement, active branches, state changes, depth transition, source reveal, prediction feedback. Keep transitions short and interruptible, support pause, reduced motion and keyboard alternatives. Use existing motion components. Focus remains visible, labels and code wrap correctly, interactive elements are accessible, and mobile layouts remain usable. Test 1440, 1280, 390 and 320 CSS px for affected views. Preserve direct technical navigation, source dialog focus restoration and graph usability.

## 11. Implementation sequence and gates

### Batch A — Foundation + dual-depth product (10.1–10.3)

- Audit actual existing contracts and routes; record gaps and decisions in progress log.
- Implement shared subject/depth contracts, preference, scoped caching and bounded fallbacks.
- Implement one complete vertical slice on existing indexed evidence BEFORE expanding. Prefer a supported notes filter reversal or similarly established flow; authentication is a design example, not required if source does not support it.
- Vertical slice: Today recommendation → Understand guided story → Simple/Detailed/Technical switch → real source → optional deterministic prediction → return/resume. Include technical direct entry and revision-correct evidence.
- Extend to onboarding, all four routes and learning paths without removing technical tools.
- Gate: one coherent real-data lesson, all three depths, actual source, technical access, provider-disabled fallback, no contradiction in checked facts, preference and navigation preserved. Browser evidence at desktop/mobile. No new inference for cached switches.

### Batch B — Interactive lab + teacher (10.4–10.5)

- Build initial six registry experiences, prioritizing a small number of genuinely useful configurations rather than generic empty shells.
- Integrate contextual teacher actions and relevant learning history. Test alternative explanation and optional feedback.
- Gate: all implemented simulators have correct deterministic state transitions, reset, keyboard/reduced-motion behavior and zero inference for interactions; project bindings are accurate or explicitly generic; teacher remains useful with provider unavailable and respects source sharing.
- Extend additional component types only if existing evidence/quality supports them. Document unsupported types rather than inventing behavior.

### Batch C — Continuous learning + release candidate (10.6–10.7)

- Connect changes and snapshot publication to relevant lessons, cache invalidation and resume behavior.
- Perform integrated endpoint and browser tests, compare with pre-V4 baseline, preserve M8/M9 gates.
- Prepare fresh user study and independent evaluation. Do not label simulated personas or agent tests as human learning outcomes.
- Gate: real revision transition, behavior-first change explanation, corresponding learning opportunity, correct historical links and cache behavior; technical workflows remain intact. All achievable regressions pass and blockers are explicit.

## 12. Acceptance and validation

Proposed V4 gates (freeze definitions before evaluation; do not lower to pass):

| Criterion | Target and measurement |
|---|---|
| First useful explanation | Within two deliberate actions after indexing completes and project is ready; measure from project entry |
| Technical access | At most two actions from related guided content; direct routes still work |
| Cached depth switch | No inference or embedding request; visible response without waiting for generation; record latency |
| Cross-depth consistency | Zero known factual contradictions in independently checked sample; record unknown claims separately |
| Evidence integrity | Correct project/revision/range on all tested links, including earlier/current comparisons |
| Simulations | Correct deterministic outcomes in tested cases; zero actual repository mutations or model requests per interaction |
| Provider unavailable | Useful bounded content and direct technical tools; no invented answers |
| Usability/accessibility | Actual browser keyboard, focus, narrow layouts, normal/reduced motion; no accepted technical regressions |
| Learning state | Correct attempt-based transitions; no invented mastery or loss on switching |
| Learning effectiveness | Fresh before/after and transfer tasks with real participants; record observed outcomes, not assumed scores |

### Testing strategy

Unit: schema validation, facts/provenance, depth selection, registry rejection, simulations, cache keys and history transitions. Integration: real API paths, authorization/source sharing, same-HEAD distinct worktrees, failed publication, missing evidence and provider-disabled states. Browser: first-use flow, all four routes, direct technical links, depth and experiment state, teacher actions, previous/current citations, accessibility and responsive behavior. Run existing regression suites and production build; report platform skips and unavailable environment. Freeze new development/held-out tasks independently, avoid tuning on known held-out cases. Use offline mocks for behavior tests, not as proof of live semantic quality.

### Independent evaluation and user study

Use Work as read-only independent reviewer at batch boundaries, especially after the vertical slice and final integration. Give it real reproducible commands and evidence. Ask non-technical/vibe-coder participants to explain a feature in their own words, predict a new scenario and find supporting source if desired. Ask students and engineers to complete realistic investigation tasks. Measure time, actions, errors, confusion, perceived clarity, before/after understanding and ability to transfer learning. Do not invent participants or declare learning effectiveness based solely on tests. Actual live-model evaluation needs a separately authorized budget and must preserve the frozen M9 pilot.

## 13. Release conditions and non-goals

Do not claim release ready until documented M8, M9 and V4 release gates are resolved or explicitly waived by the owner with rationale. In particular, independent indexing/reduced-motion checks, fresh semantic quality grading, capability/trace recall, performance and real learning usefulness remain separate requirements.

Non-goals: new parser architecture, universal runtime tracing, arbitrary generated executable simulations, separate beginner/expert apps, a forced AI chatbot, source-sharing changes, new provider experiments, mandatory quizzes, fabricated confidence/mastery metrics, new visual theme, or automatic deployment/merge.

## 14. Delivery protocol

Use `PLAN-V4.md` or `plan-v4.md` consistently (this file is `plan-v4.md`). Update existing `ROADMAP.md` and `V3_PROGRESS.md` plus a small V4 acceptance record if needed. Preserve user changes and untracked files. Use conventional commits without AI attribution; no unrelated refactors or subagents. Resolve only relevant installed skills (frontend design, taste, motion, accessibility, Playwright) using the existing resolver. No broad skill loading. Skills improve craftsmanship, not reinterpret approved direction.

At each batch checkpoint report production changes, tests, browser screenshots/recordings, evidence limitations, offline/live request counts, gate status, commit hashes and exact reproduction commands. Clearly separate implemented, independently verified, experimental, failed and blocked. When a task is blocked, continue independent safe work; do not hide the blocker. Avoid unnecessary inference, provider retries, and repeated broad investigations.

**Final product test:** A user can discover what their software does, understand how one feature works, experiment with an important idea, explain the behavior in their own words, and open the exact implementation whenever they want. An experienced engineer can skip straight to the investigation. Both experiences describe the same software accurately.
