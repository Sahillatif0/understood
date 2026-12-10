# V4.5 generation bottleneck

## Confirmed findings

| Historical request                                                               | Provider result                                                    | Retained rejected-output diagnostics                                                                                                                    |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Groq JSON object, 5,529 bytes, 650-token ceiling                                 | HTTP 400, `json_validate_failed`, `req_01m9b9arwbeja8j4mew5cg0477` | Zero characters, JSON parse failed. This mode transmitted no explicit field schema.                                                                     |
| Groq strict compact JSON Schema, 5,460 bytes, 3,072-token ceiling, low reasoning | HTTP 400, `json_validate_failed`, `req_01m9bn7rbpe2dtfs3tgdg6n7ya` | 1,424 characters, syntactically valid JSON. No body, structural signature, validation path, finish reason, usage or served-model identity was retained. |

The frozen schema requires every declared property, closes both object types, and uses strings, enums, nullable unions and arrays. Groq documents strict mode for the requested GPT-OSS model. No retained output can be compared field by field, so missing fields, wrong types, unsupported constraints and provider-side inconsistency all remain undetermined. Parseable JSON alone does not establish schema conformance. The evidence does not establish a completion-limit failure. [Groq structured outputs](https://console.groq.com/docs/structured-outputs)

The existing SVG, React and animation renderer is the default for diagrams and experiments designed with the V4.5 declarative visual language. The separate Images API remains disabled by default and requires a configured key, sharing permission and explicit approval of the illustration brief. The planned compact comparison reuses the compact lesson contract and its existing reading and catalog blocks. It does not request newly authored V4.5 Director storyboards.

## Experimental local validation

The adapter can omit provider response formatting via the isolated `plain_experiment=True` proposal service option. Normal routes, provider defaults, the compact strict request and its cache identity are preserved. The new experiment uses a separate cache key and the existing transport's consent checks.

Local parsing accepts a single bounded JSON object, including one in a Markdown fence or surrounded by plain prose. It rejects duplicate keys, extra structured values, malformed or oversized output and incomplete provider completion. The compact validator still enforces facts, citations, limits and explicit uncertainty. Invalid optional analogy or experiment material is discarded independently. An invalid or absent reading technique becomes a neutral annotated-source reading of the same facts. The valid result uses the existing V4.5 answer renderer and cited source tools. Local validation checks citation membership and contract shape. It cannot independently prove that every generated claim follows semantically from its citation.

## Prepared requests

Both requests use the existing Groq Chat Completions adapter, `openai/gpt-oss-120b`, and low reasoning. Only a separate approval can enable dispatch.

| Order | Request                                   | Payload and completion ceiling                                                                                                                                                                                         | Serialized bytes and SHA-256                                                    |
| ----- | ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| 1     | Synthetic strict-schema check             | Prompt asks for `{"ok":true}`. One closed object with a required Boolean `ok`, empty user data, and a 128-token completion ceiling. No repository data.                                                                | 435 bytes, `aec03ee0d556e89649d866f0ca356a78885c4aca607591c9d406c0c38d49c7e5`   |
| 2     | Frozen lesson in ordinary completion mode | Same MyPortfolio question, system message, citation IDs and ordered `ProjectIndex.tsx:28–53` and `:1–26` excerpts at `010aa3ac`. Same model, low reasoning and 3,072-token ceiling. Only `response_format` is removed. | 4,514 bytes, `720769d09ce948d8ee1947614bc7c0e884eb54e637a69b8f8bcb6ea2db144fb7` |

The offline capture used the real adapter serializer with an HTTPX mock as its only transport. It proved the strict baseline still serializes to 5,460 bytes with SHA-256 `79ba8de7b433fae48003e30bd4952fcd64ac4cfbb7f696e1b5fdfbcef30a12f9`. It then removed the strict request's response-format field and compared the resulting object with the ordinary request.

Focused verification passed 89 tests with one skip, including citation rejection, incomplete output, optional presentation recovery and denied sharing before transport. Ruff lint and format checks passed.

From `apps/api`, reproduce the capture using the existing local reviewed artifacts:

```powershell
uv run --locked python -m tests.prepare_teaching_comparison ../../test-results/v4/real-world/final-live/capture-1.json ../../test-results/v4/real-world/compact-teaching-experiment/reviewed-sha256.txt
uv run --locked pytest -q tests/test_compact_teaching.py tests/test_retrieval.py tests/test_teaching_director.py tests/test_repository_facts.py
```

The smallest diagnostic budget is **two new physical requests**, one per comparison. The first can be authorized alone without source transmission. The second requires explicit approval of the two reviewed excerpts and the corresponding isolated repository sharing permission. On a later run, verify the hashes before dispatch, record each physical call before it leaves the process, and restore sharing after the scoped call. Use zero retries, fallbacks, remote embeddings, image requests or reserved slots.

A synthetic pass shows only that basic strict-schema generation works in that configuration. A valid ordinary lesson would establish a working completion and local-validation path for this particular request. It would still need independent source grading and Chromium rendering, depth switching, citation access and cached reopening. The frozen prompt relied in part on the provider schema to describe its fields, so an ordinary response that omits required fields would be inconclusive about a separately instructed ordinary format. Keep that distinction in the live result and preserve the original comparisons.
