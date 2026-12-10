# V4 final live teaching evaluation

This is a separate follow-up at `92d9c31`. The original integrated pilot's discovery and failed teaching request remain recorded as run. Of the remaining two authorized physical requests, this run consumed one and withheld the other under the existing first-provider-failure stopping rule. The six frozen Milestone 9 requests remain reserved.

## Preflight and accounting controls

Chromium used the production **Teach me how it works** and **Ask about this capability** controls. A local transport guard forwarded those requests to the current FastAPI routes attached to the original isolated index. MyPortfolio's existing persisted discovery artifact returned zero requests on read. No new discovery was generated. Capture-only runs collected each serialized request before authorization at the transport boundary. The live guard checked the reviewed SHA-256 and source contents against the selected index and pinned Git revision, and wrote a physical request record before dispatch. It allowed at most one request per case, with zero transport retries and no second provider. Remote embeddings remained disabled.

The initial request count for this follow-up was zero. Scoped sharing was enabled on the evaluated isolated entry only for the corresponding capture or live call and restored in cleanup. The final repository read confirmed sharing off for all entries. The original pilot artifacts and ledger were preserved.

## Case 1 · MyPortfolio

Pinned revision `010aa3acbc35ac8e183b72e45b82fcfaea6d870e`. The cached **Explore projects** proposal opened its exact scoped lesson route. The production request sent just `src/components/ProjectIndex.tsx:28–53` and `:1–26` (2,658 source characters), from the pinned source. These establish the local `PROJECTS` array, per-project rows, and the link shown only for a truthy `href`. The pack includes concrete contrast: Fyndo and FlexPro have URLs, while IT KING Platform and Judgment OS lack them. The excerpt cannot establish whether an external destination currently works. The prompt asked for an everyday example and implementation detail.

The Responses endpoint returned **HTTP 200**, then one SSE `error` event (225 received bytes). There was no model output or successful terminal completion. Diagnostics classified it as `provider_rejection`, and application validation recorded `provider_failed`. Provider error code, request identifier, served model and usage were unavailable. The observable failure signature matches the original pilot error. This evidence does not establish a shared underlying cause or explain why the provider rejected the smaller request.

There was no generated lesson to grade. The exact application response was:

```text
No grounded answer was established. Candidate source excerpts:
[1] src/components/ProjectIndex.tsx:28–53
[2] src/components/ProjectIndex.tsx:1–26
```

Chromium displayed the actual fallback at 1440 × 900 and 390 × 844, retained the selected proposal, and showed **Retry lesson** without raw provider text. No retry was made. A separate check with provider sharing off confirmed the failed generation had not created a saved lesson. From the same proposal, keyboard activation of **Investigate technically** opened the pinned source at line 28. That check made zero inference requests. Long code lines scroll within the mobile source excerpt. The cached proposal's limitation about the missing array describes its earlier discovery pack, but the fallback now shows the array. The UI does not make that scope distinction explicit.

## Case 2 · TuraVil

Pinned revision `6e797542eb2601b477cf9cb0d9f52190512ccdd4`. Chromium selected the source-derived inquiry capability for offline capture. Nine excerpts included the form, its input configuration, and `src/app/contact/actions.ts:21–58`. Those ranges establish the submission handoff, the validation call, the early return when delivery configuration is missing, the outbound Resend request and the response check. The full validation schema was outside the supplied ranges, and two incidental motion-preview excerpts contributed no evidence to this task. The pack can explain the decision flow and service response. It cannot confirm actual inbox receipt.

**Withheld after the provider failure in case 1.** No artifact or teaching strategy was generated. Its contextual question path keeps a response mounted in the current panel, but does not use the proposal lesson's persisted cache. Durable reopening for this path remains unverified and would require more than this run's one request for the case.

## Usage and verdict

| Case        | Physical requests |           Serialized input | Adapter / endpoint | Result                                                 |
| ----------- | ----------------: | -------------------------: | ------------------ | ------------------------------------------------------ |
| MyPortfolio |                 1 |                5,547 bytes | 5.205 s / 5.420 s  | HTTP 200, terminal stream error, local source excerpts |
| TuraVil     |                 0 | 11,023 bytes captured only | —                  | Withheld                                               |

Requested provider and model were ChatGPT Responses and `gpt-6.1-terra`, using JSON-object mode, low reasoning, `store:false` and `stream:true`. Token usage and served model are unavailable. There were zero inference retries, automatic fallback requests or remote embeddings. The local source excerpts involved no additional provider request. One integrated-pilot slot remains unused.

No live teaching blocks were produced, so beginner accessibility, analogy and visual choice, interactive depth switching and successful lesson cache reopening cannot be graded. Source inspection and feature discovery remain usable for supervised personal alpha. Integrated live teaching remains unverified for personal alpha. This run evaluates neither human learning nor public-release readiness.

Local artifacts under `test-results/v4/real-world/final-live/` include the exact captures, diagnostics, physical ledger, actual desktop and mobile fallback screenshots, keyboard source inspection and a Chromium WebM. They remain local with the repository excerpts. Production code and prompts were unchanged.
