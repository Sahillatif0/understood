# Understood teaching release checklist

Goal: a newcomer can open an unfamiliar repository, understand its purpose and callers,
find an action, follow its behavior, predict an outcome, and locate the code that proves it.
This checklist tracks the [general teaching pipeline](GENERAL_TEACHING_PIPELINE.md).
A passing test does not turn partial support into a finished product.

| Stage | Verified | Still needed before calling it complete |
| --- | --- | --- |
| 1. Freeze and index | Tests and browser runs use pinned snapshots; Conduit works with README withheld. | Show a learner what was omitted and whether a previous lesson is stale; independently verify partial and unsupported repos alongside refresh. |
| 2. Discover entry points | Browser paths verified across screen, API, full-stack, Celery, CLI and Python library surfaces. Portal state registry entries work without routing URLs. | Hold out more frameworks, module layouts and dynamic registration patterns. Measure missed and incorrect entries, not only successes. |
| 3. Map caller to capability | The same map exposes supported surfaces and distinguishes source declarations from proven behavior. | Make purpose and concrete capabilities clear on sparse repos. Tie actor claims to evidence, distinguish caller roles from access rules, and measure missed core features. |
| 4. Trace action to result | Conduit form to request; Flask/FastAPI API to queue, worker return and result-reader source. | Finish browser-visible outcome and backend paths for real user journeys, beginning with Haqdaar and the Portal sign-in handoff. Show where external evidence ends. |
| 5. Teach and verify a prediction | The worker lesson contrasts task ID and worker output and includes a grounded changed-input question. | Consistent Simple, Detailed and Technical depth; score newcomer comprehension. Only run a bounded AI comparison if evidence shows a gap and test usage is authorized. |
| 6. Publish and compare | Review branch and CI verify the software build, not the teaching claim. | Walk the entire release matrix on a pinned candidate and compare with fresh repo chat. Score purpose/caller, feature discovery, changed-input prediction and exact source separately. Do not declare a teaching pass without results. |

## Current verified path: background task

Browser with the production build, real API and PostgreSQL; no provider calls and no task
execution. From the map, a learner can follow the POST declaration, the queue call, the
immediate task ID, the worker return, and the sibling GET that reads Celery status/result.
The walkthrough distinguishes declaration from configured runtime delivery and stops before
claiming retry behavior or client rendering. The correct prediction for a nonnumeric
argument reaching the built-in conversion is that it stops before the queue call.

- Flask/Celery at `5c66be55b203d5a5f0522c5f535f8af121ee753c`: original repository root.
- FastAPI/Celery at `191ff138701777838c363772253f73a276c16d68`: `project/` indexed as root, matching the web and worker working directory. No README in the scoped index.

## Opening brief without a README

In Conduit at `ee72eba4056392c95a27bc48d385d3f54ba38a18`, the opening brief can
quote “A place to share your knowledge.” from the uniquely linked landing-screen
source (`src/components/Home/Banner.js:13`). No README, app name, file name,
or phrase is required as an extraction rule. The map opens declared screen journeys
from the current-user navigation groups when the destination resolves unambiguously.
Those groups show what the navigation source declares, not who is authorized.

The detector leaves the description blank on unsupported or ambiguous layouts.
The same check returned no copy for Haqdaar or Portal; this remains a coverage gap,
not evidence that either project lacks a purpose. Haqdaar’s existing simulated
Apply Wizard flow was also rechecked independently on mobile and desktop: the
retake blocks submission, then a passing flow shows Submitted and the
“My Applications” reference backed by `frontend/src/e2e/golden_path.spec.ts:62`.
No live application was submitted.

### Entry-document descriptions

When there is no linked JSX introduction, the capability map can quote the
description from a single eligible indexed `index.html`. It cites the metadata
rather than presenting it as rendered app copy. Boilerplate Create React App
descriptions, examples, documentation and ambiguous multi-entry snapshots do
not provide an opening claim. Ingestion adds entry documents only; existing
published snapshots are not rewritten when the same commit is refreshed.

Haqdaar at `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f`, with all README
files withheld: the map describes the voice-and-picture widow-support grant
prototype, preserves the “Not an official government service” disclaimer,
and links to `frontend/index.html:7`. Ghost Portal’s scaffold description
remains withheld. This is a purpose claim from project source, not verification
that a feature works, an entitlement decision, or a complete role inventory.
