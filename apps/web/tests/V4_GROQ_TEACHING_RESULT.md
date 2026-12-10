# V4 single-request Groq teaching evaluation

The authorized experiment at `721018d` **did not produce Understood's first validated live interactive lesson**. Groq rejected the response in JSON-object mode with HTTP 400 and `json_validate_failed`. The provider supplied no generated content, usage, served model or finish reason. This result does not establish truncation or the reason JSON validation failed.

## Request and controls

Chromium opened the cached **Explore projects** proposal from the original MyPortfolio index at `010aa3acbc35ac8e183b72e45b82fcfaea6d870e` and activated **Teach me how it works**. The discovery GET reported zero requests and retained its ChatGPT provider identity. The test selected the existing Groq factory and a Groq-specific cache identity only for the proposal lesson. An offline capture confirmed that this lesson cache was cold before dispatch.

The wire guard matched the approved 5,529-byte request and the frozen ChatGPT instructions, question, evidence order and citation IDs. The only source sent was `src/components/ProjectIndex.tsx:28–53` followed by `:1–26`. Both ranges matched the indexed text and pinned Git revision. The existing non-streaming Chat Completions adapter requested `openai/gpt-oss-120b`, JSON-object mode and `max_tokens:650`.

| Measure                                | Observed                                                                         |
| -------------------------------------- | -------------------------------------------------------------------------------- |
| Physical requests                      | **1 Groq**, zero ChatGPT, retries, secondary model requests or remote embeddings |
| Provider HTTP status and code          | 400, `json_validate_failed`                                                      |
| Provider request ID                    | `req_01m9b9arwbeja8j4mew5cg0477`                                                 |
| Requested / served model               | `openai/gpt-oss-120b` / unavailable                                              |
| Token usage / finish reason            | Unavailable / unavailable                                                        |
| Adapter / application endpoint elapsed | **3.423 s / 3.862 s**                                                            |
| Application status                     | `provider_failed`, `lesson_status=failed`, cache miss                            |

Groq's sanitized error metadata indicated an empty failed generation. No model answer reached the application's teaching schema or citation checks. Source grounding, beginner language, analogy, visual strategy, interactive blocks and technical depth therefore remain ungraded. The packet establishes the hard-coded project list, the per-record rows and the conditional `href` rule. It supplies no evidence of current external link availability.

## Actual browser result

Chromium displayed the real response at 1440 × 900 and 390 × 844, retained the proposal and showed **Retry lesson** with source exploration. The mobile page had no page-level horizontal overflow. The browser recorded zero additional POSTs after the result. No retry or lesson reopening was attempted after the provider failure. There were no teaching steps, depths or generated citations to exercise.

```text
No grounded answer was established. Candidate source excerpts:
[1] src/components/ProjectIndex.tsx:28–53
[2] src/components/ProjectIndex.tsx:1–26
```

The earlier ChatGPT baseline received an SSE error after HTTP 200 on the equivalent lesson. This request received a JSON-validation error before any application validation. The comparison establishes two distinct observed failures and leaves their underlying causes unresolved.

Local artifacts are under `test-results/v4/real-world/groq-confirmation/`: `actual-response.png`, `actual-mobile.png`, `motion/`, the physical ledger, diagnostics and exact application response. No mocked lesson was substituted. Sharing was restored to off and production generation remained ChatGPT Responses. The one remaining integrated-pilot slot and six frozen Milestone 9 slots were preserved. Production code and prompts were unchanged.
