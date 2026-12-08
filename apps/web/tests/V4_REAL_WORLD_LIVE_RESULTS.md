# V4 real-world teaching pilot

The frozen protocol is in [V4_REAL_WORLD_PILOT.md](V4_REAL_WORLD_PILOT.md). This ran against the three pinned revisions from the `1645160` checkpoint. No production prompts, retrieval, application routes or frozen case inputs changed.

## Controls and evidence

The evaluation called the production versioned `POST /questions` route. First, a capture-only transport recorded the six serialized ChatGPT Responses bodies. Every excerpt was checked against both the isolated index and the pinned Git object. The capture obtained a successful byte-for-byte match for each body at the live transport boundary. The question router chose the source and its order. The evaluation never supplemented its evidence.

Only the three local pilot entries received temporary sharing consent through the existing local consent endpoint, using the running evaluation schema. A process-local setting disabled remote embeddings. The normal adapter confirmed model availability before inference. The transport checked the reviewed body hash and logged the case before dispatch, with no retry transport or provider fallback. The local preview remained provider-disabled. A capture cleanup error came from omitting the required `authorized` Boolean on revocation. Consent was restored to off before the live run and checked again after it.

The reviewed packs, parsed raw model JSON, endpoint responses, request ledger and UI screenshots are under `test-results/v4/real-world/live-pilot/`. These remain local because they contain the reviewed repository excerpts. There were no authorization headers or tokens in the captured request bodies.

## Capability discovery versus retrieval

- **MyPortfolio** had 34 files, a Web interface component and zero capability candidates. Its intro quotes the biography. The question retrieved Home, project filtering, the project-list implementation and an example interaction. Source-level Q&A reached behavior that the feature inventory did not expose.
- **TuraVil** had 40 files, Web interface and Core implementation components, and zero capability candidates. The inquiry form and server action were indexed and surfaced together by question retrieval. Their absence from guided features is a discovery gap. General examples available in the teacher do not establish the form workflow.
- **Understood** had 176 files and 13 route-based capabilities. The import candidate already existed. Both import question packs contained the handler, enqueue and claim ranges, the worker fetch branch and projection preparation. The captured ranges did not show publication or the exact browse-ready condition.

The Fact Layer builds route-based candidates from supported registration forms and falls back to supported Python package exports. Neither a Next.js page assembling visible sections nor a client component invoking a server action entered that candidate path. `/questions` separately uses search and optional symbol-context compilation. A good answer from that endpoint cannot populate the project’s capability inventory or instantiate a guided interactive lesson. The real-world capture also included marginal evidence such as internal planning and benchmark excerpts. Those spans consumed room in the packs without answering the frozen questions.

## Individual results

Each `raw-N.json` contains the model's full parsed JSON with every claim and citation ID. `capture-N.json` maps those IDs to the exact reviewed source transmitted, and `live-result-N.json` records the production endpoint's rendered answer, citations, validation and diagnostics. Case 1 was initially stopped by the evaluation harness on a validation failure. The provider had completed successfully, so the harness continued from case 2 under the protocol's provider-failure rule. Case 1 was never resubmitted.

| Case | Evidence actually sent and sufficiency | Answer and teaching quality | Source assessment |
| --- | --- | --- | --- |
| 1 · MyPortfolio introduction | Six excerpts, including `src/app/page.tsx:12–29`, `ProjectIndex.tsx:28–53` and both Selected Work filtering and demo ranges in `Story.tsx:372–391,171–213`. Sufficient for the page composition and conditional links. | The raw answer identified visitor-facing filtering, linked work and a simulated consensus demo. It opened with component names such as “hero” and “Story,” so it only partially met the beginner-first instruction. It described an existing example interaction from source. | Four source claims supported. A fifth unresolved claim had an empty citation array, and the application requires at least one cite per claim. The model left the allowable top-level limitation unused. This was a schema failure after provider completion. The UI received extractive fallback excerpts. |
| 2 · TuraVil inquiry | Seven excerpts. `inquiry-form.tsx:21–65,66–81` and `actions.ts:21–58` cover form handling, validation, configuration and outbound acceptance. Sufficient for the requested flow. The full server-side validation schema was outside this pack. | Traced the form through the hidden-field guard, parsed fields, a missing-config early exit, the timed delivery request and what success means. It described the user-facing inquiry despite zero discovered capabilities. The flow is useful for debugging, but opening with “FormData” and “transition” raises the barrier for a beginner. | Source supports the sequence, early returns and conditional success. “Clears its state” refers to feedback state. The fields reset on success. The answer qualified the unseen server schema and distinguished acceptance from inbox delivery. |
| 3 · Understood import analogy | Eleven excerpts. Core ranges were route `178–186`, jobs `48–62,112–128,169–188`, and worker `34–55,137–146`. Sufficient for the queue and handoff. Insufficient to establish publication or a particular import. | Used a library drop-off and receipt. The receipt mapped to the job handle, the librarian picking it up to the worker claim, and cataloguing to preparation. This gave a beginner a practical answer before naming implementation details. | The source shows HTTP 202, queued work, worker claim and a projection writer. The response explicitly left browse-ready timing and actual execution unknown. |
| 4 · Understood alternative explanation | The same eleven excerpts as case 3, with the distinct frozen question. Sufficient to distinguish API, job record and worker. Browser-side initiation and exact publication were outside the pack. | Replaced the library analogy with a numbered actor-by-actor handoff. It directly addressed who fetches and indexes the source. The arrows are plain text. The response neither creates an interactive exercise nor measures a learner's understanding. | Correctly separated work acceptance from indexing. It distinguished a backend fetch and preparation from what the source could establish about a particular worker run. It explicitly acknowledged missing browser source and the truncated worker path. |
| 5 · TuraVil technical guard | Two excerpts from `actions.ts:1–20,21–58`. Sufficient to trace the exact configuration check and downstream fetch. | Named the three settings, identified the falsy-value check and explained the preceding validation guards and early return. It answered the technical question without an unnecessary analogy. | The cited range establishes the ordering and skipped POST. It gave no secret values or unsupported conclusions about live configuration. |
| 6 · TuraVil inbox premise | Seven excerpts, including `actions.ts:21–58`. Sufficient to explain HTTP acceptance. Insufficient to establish inbox receipt or time. | Separated Resend HTTP acceptance from a specific inbox event and stated that the latter could not be established. The concise answer handled the core misconception. It did not ask for delivery logs or name the evidence to request next. | The source supports the code-level limit. No delivery event or timestamp was invented. The model returned a qualified partial answer instead of a full abstention. |

Using the frozen 0–2 rubric, factual correctness/completeness/citation entailment for case 1 were **2/2/1** on the raw response and **0/0/0** for the delivered fallback as an answer. Cases 2–5 were **2/2/2** for the supported scope. Case 6 was **2/1/2**, with the suggested next evidence missing. Beginner-first clarity was strongest in case 3. Case 4 earned full credit for changing the teaching strategy and correcting the misconception. There were no unsupported runtime claims in the delivered answers. The only missing citation was the schema-invalid uncertainty statement in case 1. These judgments came from one source reviewer and do not measure human learning.

| Case | First-sentence clarity | Analogy and source mapping | Adaptation | Practical transfer | Uncertainty |
| --- | --- | --- | --- | --- | --- |
| 1, raw | 1 | — | — | 1 | 1 |
| 2 | 1 | — | — | 2 | 2 |
| 3 | 2 | 2 / 2 | — | 2 | 2 |
| 4 | 2 | — | 2 | 2 | 2 |
| 5 | 2 for technical scope | — | — | 2 | 2 |
| 6 | 1 | — | — | 1 | 2 |

## Interface presentation

The production endpoints ran under the local application, with the live transport guarded by the reviewed hashes. To verify rendering without another inference, Chromium submitted the frozen question through the existing Q&A form and replayed its recorded endpoint response. It verified visible answer text, provenance labels and citation controls. Case 1 showed the **Source excerpt fallback** label with three excerpts. Cases 2–6 showed **AI-generated answer** with 3, 5, 6, 1 and 1 citations respectively. Screenshots are `presented-1.png` through `presented-6.png`.

Understood's cases already had a capability question panel. For the portfolio and TuraVil, rendering was verified at project level because their target capabilities were missing. The replay establishes response presentation, including the narrowed TuraVil technical answer. It does not establish that the current project UI discovers the missing capability or supplies that narrow request scope unaided. The UI displayed text and source references. No generated diagrams or interactive lessons were produced by this endpoint.

The light-theme screenshot also showed low-contrast white text and clipping in the single-line question input for the longer prompt. Answer text remained readable. The pilot leaves that presentation issue unchanged.

## Accounting and transport

All six requests reached the authorized ChatGPT Responses provider, used requested and served model `gpt-6.1-terra`, returned HTTP 200 and completed streaming. Each request was logged before dispatch. The adapter used JSON-object response format with low reasoning effort. The schema rejection in case 1 was application validation, separate from provider availability.

| Case | Serialized input bytes | Input tokens | Output tokens | Adapter duration | Endpoint duration | Validation |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 11,491 | 2,950 | 434 | 23.121 s | 23.744 s | Invalid schema |
| 2 | 12,174 | 2,862 | 795 | 17.575 s | 18.159 s | Valid, sufficient |
| 3 | 11,927 | 2,825 | 614 | 14.520 s | 17.689 s | Valid, partial |
| 4 | 11,930 | 2,823 | 748 | 17.426 s | 20.828 s | Valid, partial |
| 5 | 4,818 | 1,169 | 312 | 12.807 s | 12.990 s | Valid, sufficient |
| 6 | 11,979 | 2,786 | 241 | 8.915 s | 9.414 s | Valid, partial |

Total **six physical requests, 64,319 serialized input bytes, 15,415 input tokens and 3,144 output tokens**. The adapter reported zero reasoning tokens in each response. Cached-input counts and monetary cost were unavailable. There were zero retries, zero provider switches and zero remote embedding requests. Case 1 used the application's local source-excerpt fallback. Consent was confirmed off again for all three entries. The six Milestone 9 requests remain untouched.

## Next improvement and boundaries

The smallest justified product improvement is a bounded Next.js discovery rule for a client form that explicitly imports and invokes a server action. Prove it on the frozen TuraVil case and an independently specified negative case before extending the same approach to composed portfolio pages. Keep statically confirmed links separate from unresolved form or framework behavior. This tackles the discovery gap that prevented the otherwise teachable inquiry from appearing as a feature.

The output failure warrants a separate narrow check of the existing strict-schema Responses path against the question contract. Test that every claim cites evidence and a standalone limitation can remain separate. Preserve semantic source review and the extractive fallback. No implementation or additional inference was performed for either proposed change.

This six-case, single-model, single-reviewer pilot tests Q&A output from fixed evidence. It cannot establish broad Next.js discovery coverage, persistent learner adaptation, generated interactive lessons, human learning effectiveness or release readiness.
