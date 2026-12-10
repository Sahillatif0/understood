# V4 compact strict teaching experiment

Prepared offline from `1c5f5a3`. Neither previous provider failure establishes that the former 650-token limit caused it. This experiment changes the contract, provider output format, reasoning setting and completion budget together. It tests whether that combination can produce one usable lesson. It does not isolate any one cause.

## Contract and request

|                                                 | Previous Groq lesson        | Compact experiment                    |
| ----------------------------------------------- | --------------------------- | ------------------------------------- |
| System instructions                             | 1,759 bytes                 | 748 bytes                             |
| Provider format                                 | JSON object, no schema sent | Strict JSON Schema, 833 compact bytes |
| Serialized body for the same subject and source | 5,529 bytes                 | **5,460 bytes**                       |
| Completion ceiling                              | 650 tokens                  | **3,072 tokens**                      |
| Reasoning                                       | Provider default            | Explicit low                          |
| Model                                           | `openai/gpt-oss-120b`       | Same                                  |

The old model response included separate arrays of claims and teaching blocks. It repeated UUIDs and claim indices and could restate the same content across blocks. The compact output orders shared facts once. Each fact contains plain language, an optional technical elaboration, short excerpt numbers, and direct or inferred provenance. One technique selects how to present the steps. Analogy, catalog experiment, and limitation are nullable. An empty fact list with a limitation represents insufficient evidence, replacing the answerability Boolean. The existing frontend owns titles, navigation, structured steps, citations, prediction controls and layout.

The normalizer builds the existing answer and teaching blocks from those facts, recovering the exact citation IDs from the evidence pack. Simple uses plain wording, Detailed uses technical prose where present, and Technical also exposes the exact source range. The normal walkthrough, analogy and generic experiment still work through the current teaching registry. No model-authored executable examples are used. The legacy answer schema and its cache identity were checked against the prior commit and remain unchanged. The compact experiment has a separate cache namespace including its prompt, schema, model identity, reasoning and budget.

Both objects in the provider schema require every property and disallow extra keys. Optional values use explicit nullable unions. No references, complex conditionals, format constraints or numeric and length limits are sent in the schema. Local validation enforces bounds, known strategies, nonempty distinct in-pack citations for positive claims and at least two facts for an interactive lesson. A real-looking source reference alone does not prove semantic support. Manual grading still rejects claims the cited code does not establish. [Groq structured output subset](https://console.groq.com/docs/structured-outputs)

## Offline verification

The actual production lesson route compiled and captured the prepared Groq request. It used the existing saved **Explore projects** proposal at MyPortfolio `010aa3acbc35ac8e183b72e45b82fcfaea6d870e`, with zero discovery requests. Its evidence retains the original order and citation IDs: `src/components/ProjectIndex.tsx:28–53`, then `:1–26`. Only the two reviewed excerpts are in scope. The captured SHA-256 is `79ba8de7b433fae48003e30bd4952fcd64ac4cfbb7f696e1b5fdfbcef30a12f9`.

Focused provider, retrieval and proposal tests reported **75 passed, one skipped**. Negative tests rejected empty, out-of-range, duplicate and incorrectly typed citations, unresolved entries presented as positive facts, and unknown executable-looking experiment names. Abstention with an explicit gap remained valid.

Chromium displayed a **mocked** model output through the production route, normalizer and existing renderer at 1440 × 900 and 390 × 844. It showed the project-list facts as a decision sequence, a catalog-label analogy, and a clearly labeled generic filtering exercise. Keyboard stepping, depth switching, prediction feedback, and exact pinned source navigation passed. Mobile had no page-level horizontal overflow. Interactions sent zero extra POSTs. The mock cache was isolated from the live experiment identity, and a new browser reopened the saved mock after generation was disabled, with zero inference.

Local evidence under `test-results/v4/real-world/compact-teaching-experiment/` includes `captured-wire.json`, `browser-result.json`, `lesson-simple.png`, `lesson-mobile.png`, `source.png`, `cached.png`, and a Chromium recording under `motion/`. The harness modes used were `capture`, `mock`, and `verify`. They reattach the original isolated index exposed by the existing local fixture at port 18012, serve the experiment at 18016, and drive the unchanged production frontend at 13024. Mock data and screenshots are evidence of normalization and rendering only. Live completion and teaching quality remain unverified.

## Exact authorization needed

Approve **one new physical Groq request** outside the seven reserved pilot slots. Authorize only the two MyPortfolio excerpts above to Groq `openai/gpt-oss-120b` for this scoped strict lesson, with the captured body hash, low reasoning, and a maximum of 3,072 completion tokens. Use the existing configured private Groq key. Temporarily authorize sharing only on the isolated pinned entry and restore it afterwards. Allow zero ChatGPT calls, retries, fallbacks, discovery requests or remote embeddings.

The prepared local runner's `live` mode requires the saved reviewed hash, verifies the Git and indexed evidence, permits only this request to Groq and writes the physical ledger before dispatch. A later cache check can use `verify-live` with inference disabled. On provider failure, invalid output or truncation, record the result and stop. Success requires an accurate beginner explanation and a useful interactive block tied to the actual source. A generic experiment or prose-only answer alone does not pass.

No physical inference or remote embedding was used during preparation. All seven reserved slots and the historical records remain intact.
