# V4.5 live teaching and product acceptance

## Frozen compact trial

The single authorized Groq request at `cbb8567` failed before application validation. Git showed no changes to the frozen compact module or its experiment record. The isolated harness adapted only its local ports and route calling convention for V4.5. It reopened the cached **Explore projects** proposal, checked the pinned Git and indexed source independently, and confirmed the outgoing 5,460-byte request matched the reviewed SHA-256 `79ba8de7b433fae48003e30bd4952fcd64ac4cfbb7f696e1b5fdfbcef30a12f9`. Evidence remained `ProjectIndex.tsx:28–53`, then `:1–26`, at `010aa3acbc35ac8e183b72e45b82fcfaea6d870e`.

| Measurement                | Observed                                                                                                                                                                     |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Physical requests          | 1 Groq request. Zero retries, fallbacks, remote embeddings, discovery requests or image requests. All seven reserved slots preserved.                                        |
| Requested configuration    | `openai/gpt-oss-120b`, strict JSON Schema, low reasoning, 3,072 completion-token ceiling                                                                                     |
| Provider outcome           | HTTP 400, `json_validate_failed`, request `req_01m9bn7rbpe2dtfs3tgdg6n7ya`                                                                                                   |
| Sanitized failure metadata | 1,424 characters in the provider's rejected generation. It parsed as JSON. The specific validation mismatch and any role of the completion ceiling remain undetermined.      |
| Timing                     | 2,633 ms adapter, 2,951 ms application endpoint                                                                                                                              |
| Usage                      | Served model, finish reason, token usage and billed cost unavailable                                                                                                         |
| Application result         | `provider_failed`, failed lesson, no claims or teaching blocks. With inference disabled, offline reopening returned `unavailable`, cache miss, and zero generation attempts. |

Chromium showed the actual fallback at 1440 × 900 and 390 × 844. It retained the proposal, offered manual retry and technical investigation, and displayed the two indexed ranges. No retry was made. The browser made no additional POSTs during that attempt, the offline cache check made no inference, and all three pinned repositories had sharing restored to off. Prior evaluations remained intact.

There is no accepted generated lesson to transcribe. The proposal prose was AI-authored in the earlier discovery run. The current result consists of deterministic recovery copy and indexed source. The frozen pack establishes that each project row draws from the project array and that a row's link is conditional on `href`. It cannot establish whether a linked site is online. The failure leaves beginner language, analogies, teaching composition, interactive behavior, depth switching with live content, annotated code and successful artifact reopening ungraded. The compact trial is separate from the ordinary V4.5 Teaching Director and does not exercise its new composition contract.

## Visual quality

- In the earlier mobile Today view, a setup panel with several choices pushes the learning opportunity below the fold. The V4.5 view makes the active-versus-archived contrast and one lesson action visible immediately. The repeated change headline lower down still competes with the primary lesson.
- The offline Lantern capture gives the page one visual subject and a short opening. Selecting a branch changes the explanation and source, which gives the interaction a purpose. The mobile icons identify each stop, but the relationship between the two outcomes becomes clearest only after selecting the catalog. The sample totals exercise is clearly marked illustrative and feels loosely connected to the lookup story.
- The actual provider failure exposes a practical defect. The old proposal says project data is missing while the fallback displays that data immediately below. Those statements refer to different evidence packs, and the UI leaves that scope implicit. On mobile two long source panes and repeated file labels push **Investigate technically** far down, though the page itself has no horizontal overflow. Technical investigation still has an explicit entry point.

Local artifacts are under `test-results/v45/live-acceptance/compact-teaching-experiment/`, including `actual-response.png`, `actual-mobile.png`, `browser-result.json`, `diagnostics.json`, `physical.jsonl` and a WebM in `motion/`. The baseline and offline visual review use `test-results/v45/before/`, `after-final/` and `director-final/`. The Lantern and prior compact mock captures are offline comparisons.

## Illustration proposal for separate authorization

The existing exhibition-catalog analogy could use this conceptual brief:

> An exhibition wall with three project cards. Two cards carry a small address tag. A visitor sees all three cards and follows only a tagged card.

Use the direct OpenAI Images generations endpoint with `gpt-image-2.5-flare` by default or configured `gpt-image-2.5-sunburst`. The current integration requests one low-quality 1024 × 1024 PNG. It requires a separate developer API key in `UNDERSTOOD_IMAGE_API_KEY`, `UNDERSTOOD_ALLOW_IMAGE_GENERATION=true`, external source-sharing permission, local repository consent, and explicit approval of the reviewed description. The payload contains the conceptual brief and fixed Field Guide style. [Image API](https://developers.openai.com/api/reference/resources/images/methods/generate)

One authorized uncached illustration would make one physical image request. An identical request in the same revision with the same provider, model, style and brief reuses the local PNG with zero provider requests. Flare standard pricing is $5 per million text input tokens and $30 per million image output tokens, or $0.005 and $0.03 respectively per thousand tokens. A reliable total for this exact brief requires the provider's output token estimate or actual usage. No image request was executed. [Flare pricing](https://developers.openai.com/api/docs/models/gpt-image-2.5-flare) · [Image generation costs](https://developers.openai.com/api/docs/guides/image-generation#cost-and-latency)

The engineering workspace and deterministic lessons remain suitable for supervised personal alpha. Live interactive teaching, normal Director composition, and live illustrations remain open. The external indexing lifecycle, M8 independent checks, M9 gates and human learning evaluation retain their existing status.
