# Understood: one teaching pipeline for every kind of repository

**Status:** design and release criteria. The combined app already has indexing,
source-backed screen examples, Python walkthroughs and an opt-in lesson path.
The common pipeline below is not yet implemented across every project type.

## The required output

A newcomer who doesn't know what to ask should be able to explain:

1. **What is this system and who uses it?** Describe its job in plain words.
   A user might be a person, a developer calling a library, another service,
   an operator running a command, or a producer putting work on a queue.
2. **What can they do?** Show a browsable map by actor or caller and goal.
   Show supported actions first, then items with incomplete evidence. Never
   claim the map is exhaustive merely because indexing completed.
3. **How does one action work?** Show where it starts, what it needs, what the
   person or caller supplies, what happens in order, one important decision,
   and what the success and failure outputs look like when supported.
4. **Where is it implemented?** Let the learner open each source anchor and
   follow supported handoffs through handlers, domain rules, storage, workers
   or external boundaries. Show exactly where the evidence stops.
5. **Can I predict a changed input?** Give one grounded exercise when both
   outcomes are known. Reveal why after the learner commits to a prediction.
   If no test or code rule establishes an outcome, offer a source inspection
   rather than an invented simulation.

The product isn't a chat box waiting for the right question. Browsing starts
from the system's actual entry points. Chat and deeper analysis are optional.

## One pipeline, not separate apps per framework

| Stage | Input → output | Rule |
| --- | --- | --- |
| 1. Freeze and index | Repository + commit → files, symbols, routes, imports, tests, fixture anchors | Declare indexed, ignored and unsupported file types. Never run repository code for discovery. README, manifests, docs and comments are useful leads, not proof of runtime behavior. |
| 2. Discover entry points | Indexed evidence → normalized observations | Run all relevant detectors; don't pick one repo type up front. A monorepo can expose an app, a public API, a worker and a library at once. Imported aliases, state-selected views and conditional wiring must be proven or left unresolved. |
| 3. Build the capability map | Observations → grouped caller, goal, entry, evidence, coverage state | A literal route or exported name starts as an observation. Promote it to a capability when code or tests establish an action and at least one effect or output. Keep authorization separate from UI visibility. Prefer the actual label or command someone sees. |
| 4. Follow one capability | Selected entry → bounded ordered trace, decisions, outcomes, unknowns | Follow exact bindings and supported graph edges first. Check tests for input/output evidence. Don't infer a storage write or an event delivery merely because a request or enqueue appears in the code. Preserve the same pinned revision across the trace. |
| 5. Teach from a compact evidence packet | Trace + selected source ranges → Simple / Detailed / Technical, optional exercise | Start with behavior, then show how it works, then code. Use deterministic rendering for known shapes. A model can simplify or connect the packet, but it cannot invent an entry, role, side effect, dependency or outcome. Remove unsupported claims before publication. |
| 6. Publish and verify | Validated lesson → reviewable revision-scoped artifact | Keep exact source links one click away. Save the lesson only against its evidence revision. Rebuild affected entries after changes and visibly stale any previous lesson until revalidated. Observe real task comprehension separately from browser or unit-test success. |

The evidence path should read as:

    caller → entry → inputs → handler → decision → output
                                         └→ optional downstream boundary

Not every path has a UI, an API, or a database. Skip nodes that aren't present.
If a source boundary is external, name it and stop there. Do not guess across it.

## Entry detectors feed the same contract

| Project surface | What the learner starts with | Evidence to follow | What must not be inferred |
| --- | --- | --- | --- |
| Frontend | Named screen or action, e.g. Publish Article | Route or state selector → rendered button/form → bound handler → local state or declared request | Actual backend behavior or permissions from a visible button |
| Backend/API | Endpoint and its caller, e.g. an API client creating a record | Method/path registration → request schema → validation → handler → response and test | Persistence or authorization without the relevant implementation |
| Worker/service | Event, scheduled job, message consumer, or service entry point | Trigger registration → payload → handler → state update, retry rule, output or dead letter | Delivery, idempotency or retry policy from the presence of a queue |
| CLI | Command and flags | Entry point → parser → handler → stdout, stderr or exit code → test | Execution result unless an independent test establishes it |
| Library/SDK | Public method, function, or import used by a developer | Manifest/public exports → definition → inputs, return value, raised errors and usage tests | Public support from every top-level function or private helper |
| Full-stack/monorepo | Capabilities grouped by caller, with related surfaces discoverable | Join client and server only when a method/path or an explicit supported binding matches; then follow the actual handler and storage/worker links | An end-to-end connection based on names alone |
| Unrecognized/mixed | Confirmed imports, source and entry clues with a coverage note | Exact indexed evidence and targeted source search; offer unsupported parts explicitly | Invented project purpose, complete list, or ready-made example |

The type labels describe what was found, not a judgment about the whole repo.
A project can have multiple entry types, and no surface is inferred by absence of
another one. For example, no route match does not imply "library."

## Shared data and rules

Extend the current snapshot, source and graph models; don't create a second
index or another engine.

- **Anchor:** snapshot ID, path, start/end lines, excerpt hash. Resolve against
  indexed bytes before display. No line manufactured by the lesson author.
- **Observation:** kind, declared label or identifier, source anchors, detector
  and scope, and unresolved pieces. Keep raw observations available for review.
- **Capability:** stable entry identity, plain-language goal, actor/caller
  (or explicit unknown), ordered supported steps, and linked observations.
- **Step:** input, action, decision, output, or boundary; evidence IDs;
  confidence and alternatives. For decisions, record each supported branch
  and its output separately. Preserve failure and unknown paths.
- **Lesson:** capability ID, revision, evidence digest, coverage gaps, the
  three presentation depths, and an optional answerable exercise.
- **Evidence levels:** directly declared or shown by source; inferred link
  (labeled and accompanied by evidence on both sides); observed in a pinned
  test (state what that test actually asserts); unknown. A test file in the
  index does not imply the test ran.

### AI cost and correctness

- Index, identify surfaces, map entry points and retrieve sources locally.
  Zero model calls for importing, browsing, or reopening a lesson.
- For a requested lesson that needs language synthesis, send only the selected
  deduplicated excerpts, required source IDs and unknowns. Never send the whole
  repo or evaluation answers. Require source-sharing consent for a remote call.
- Initial trial budget: at most one generation request per explicitly selected
  capability and a capped packet. No silent retries, no hidden background
  generation, no unauthorised fallback. If the packet is weak, improve
  retrieval before spending inference.
- Validate that every factual claim links to relevant evidence, not just an
  existing citation ID. Verify all decision branches before offering a
  scored exercise. On failure return the grounded steps and unresolved parts.
- Cache by pinned snapshot + capability + evidence digest + schema/model
  version. Log requests, packet size, cache hits, incomplete results and
  available usage. Measure cost per useful, verified lesson, not requests alone.

## Implementation order

1. **Unify the output.** Normalize the existing screen map, request evidence,
   CLI parser results and function evidence into the shared capability shape.
   Put one browsable capability map on Today. Offer per-caller or per-surface
   views only when there are multiple meaningful choices. Don't start with a
   repo classification picker.
2. **Prove the pattern on different entry types.** Keep the existing Conduit
   and Haqdaar paths working. Add state-selected screens (e.g. Portal) and an
   API-only workflow. Then cover a job, a CLI command and a library call using
   the same contract. Add detectors incrementally and keep their unsupported
   syntax visible.
3. **Make the lesson complete for one capability at a time.** Reuse the
   current HTTP and action links, Python walkthroughs, terminal preview,
   prediction components, and exact source drawer. An incomplete trace
   should still teach what is known without calling itself complete.
4. **Add one bounded model experiment only where it adds value.** Use the
   existing revision-scoped investigation/search and authoring path. Compare
   deterministically rendered and AI-assisted views against the same
   independently graded questions; no new transport.
5. **Expand by failure category.** Keep fixed regressions for known cases and
   freeze a fresh holdout per expansion. Change the loader only if missing
   evidence was excluded at ingestion; change discovery if present but
   undetected; change retrieval if detected but not found; change teaching
   if evidence is right but the learner still can't predict or explain.

## Release gate

Use pinned, not cherry-picked evaluation cases. Start with frontend-only,
API-only, full-stack, worker/service, CLI and library. Include one mixed repo,
a README-free run and an unsupported pattern that must abstain. For every case
record: indexed files and missing evidence; required capabilities found and
incorrect suggestions; whether the right entry was reachable without knowing
a code name; exact source links; outcome prediction; and provider usage.

- **Engineering pass:** links stay inside the correct snapshot; unsupported
  actions abstain; no unsupported roles or outcomes get published. A real
  browser can reach and complete at least one grounded feature journey for
  each surface we claim to support. Existing fixtures pass on mobile and desktop.
- **Teaching pass:** on an unfamiliar repo, a learner can state the purpose and
  caller, find a feature without an identifier, predict a changed input, and
  point to the exact evidence. Four checks are scored separately; all four
  must pass for a complete task. Keep inputs and grading keys separate.
- **Differentiation check:** compare with a fresh repository chat on the same
  snapshots and tasks. Report pass rate first, then time and prompts only for
  successful tasks. Name the limitations of a small pilot.
- **Current evidence:** Conduit and Haqdaar have working candidate journeys.
  Portal's state-selected membership screens exposed a discovery gap. A real
  newcomer comparison and broad project-type coverage are still unproven.
