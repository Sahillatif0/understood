# Offline teaching holdout

A new synthetic benchmark, separate from the MyPortfolio regression. It includes an async
handoff/misconception, a prediction-friendly state rule, a short implementation lookup, a
historical comparison, and an unanswerable runtime question. It tests appropriate teaching style
as well as grounding. These are not five requests to run by default.

Run the no-network preflight:

```sh
python benchmarks/teaching_holdout/prepare.py list
python benchmarks/teaching_holdout/prepare.py restart-selection
```

Use only the emitted `packet` as provider input; keep `sha256` as boundary metadata and never
include `grading` in a prompt. The grading notes are for an independent evaluator. The preparer
does not contact any provider. For a later approved comparison, keep packet/hash and instruction
constant across providers; record differences in response modes, terminal status, and cost
instead of silently treating them as equivalent. Grade correctness and citation sufficiency
before learning quality. A provider error is a separate outcome. No automatic fallback or retries.

Pass only if all mandatory claims are supported by their cited evidence, no forbidden assertion
appears, and the chosen format helps rather than crowds the answer. Treat the appropriate
refusal to guess a runtime event as a success. Do not claim real-project generalization from
synthetic cases; corroborate later with separately scoped, previously unseen repo cases.
