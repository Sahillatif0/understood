# Understood autonomous progress

## Current objective
Produce the first useful, independently source-graded live lesson through the V4.5 workspace.

## Citation checkpoint
- Base: `ff86cab`; work on `dot/understood-autonomous`, not main.
- The previous ordinary Groq result used integer `70` for all facts, outside the two valid positions.
  The serialized contract combined positional source numbers with numeric line ranges and IDs not
  named beside the excerpts. That is an ambiguity to remove, not proof of why the model chose 70.
- The opt-in ordinary adapter now labels each excerpt with a request-local string key and lists
  the accepted keys. The output contract rejects numeric, unknown, and duplicate references. Only
  exact issued keys resolve to their original evidence IDs; no guessed remapping. Existing
  validation, permissions, provider defaults, strict experiment, and frozen diagnostics stay intact.
- The ordinary cache identity changed. The wire capture test checks that only the ordinary protocol
  changes, while original citation IDs and optional-presentation recovery remain intact.
- Offline checks: 103 passed, 4 skipped across the compact adapter, retrieval, Teaching Director,
  and repository facts suites; focused Ruff passed. Validation checks citation membership,
  not semantic entailment. No browser or live verification yet.
- Live usage in this checkpoint: **0 / 3** new physical Groq requests; seven reserved slots
  untouched. No configured Groq credential in this isolated checkout.

## Next
Use the existing configured app and the prior cold-cache proposal path with only the two approved
MyPortfolio excerpts at `010aa3ac`, and verify their exact bytes before sending. First send
one guarded ordinary request to Groq GPT-OSS 120B Low (no retries, fallback, embeddings, or images).
Restore temporary sharing permissions. Grade all claims against source before treating a valid
response as a success. Only then verify the rendered lesson in desktop and mobile, including
source navigation, interaction and cached reopening without new inference. Individual acceptance
and personal-alpha readiness remain open.
