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

## Local pilot repositories

Six additional questions in `pilot_cases.json` cover overview, feature trace, failure
diagnosis, implementation, runtime uncertainty and revision comparison. They reuse the
three repositories in the V4 pilot. These questions are held out from authoring; the
repositories have appeared in previous evaluations.

Run from the Understood checkout with local clones containing the specified commits:

```sh
python benchmarks/teaching_holdout/pilot.py --myportfolio /path/to/MyPortfolio --turavil /path/to/turavil --understood .
```

The command reads Git objects by full revision, verifies the frozen packet hashes and
prints only IDs, window counts and hashes. The repository stores references to the
windows. The evaluator separately opens `pilot_rubric.json` after recording the answer.
For each case, record each mandatory claim as supported or missing and check that each
required citation entails the relevant claim. Fail the case on any missing claim,
unsupported citation or forbidden assertion. Record provider/transport failure separately.
The offline preflight checks packet integrity only. No learner or provider score has been
collected for these six questions.

### Optional repository-disjoint case: Haqdaar

The Haqdaar question is separate from the original six-case pilot and uses a pinned
local Git revision. No Haqdaar provider call has been made. To verify its two source
windows and the frozen hash, add `--haqdaar /path/to/haqdaar` to the command above.
Keep `unseen_haqdaar_rubric.json` offline and send nothing to a provider without
separate approval. This validates provenance only, not retrieval or answer quality.
