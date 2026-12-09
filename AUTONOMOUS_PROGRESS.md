# Understood autonomous progress

## Current objective
Produce the first useful, independently source-graded live lesson through the V4.5 workspace.

## Citation checkpoint
- Dedicated branch, based on `ff86cab`; main unchanged. The opt-in ordinary adapter gives each
  excerpt an explicit request-local key and rejects numeric, unknown, and duplicate references.
  Exact issued keys resolve to their original evidence IDs. No guessed remapping. Existing provider
  defaults, transport and strict experiment are unchanged.
- Full API suite: 240 passed, 22 skipped. The isolated cold route preflight verified the two
  approved MyPortfolio windows against Git and the index, then captured the wire without egress.

## Live result: citation keys passed; source grounding did not
- One physical Groq GPT-OSS 120B Low request, no retries/fallback/embedding/image calls. HTTP 200,
  finish `stop`; 1,429 input and 388 output tokens (81 reasoning), 2,757 ms adapter,
  3,657 ms endpoint. The seven separate reserved requests were untouched. Remote source sharing
  was reset and rechecked.
- The app accepted two facts; every returned key belonged to the exact request. Independent
  source review found the link-behavior fact supported. The list-rendering fact was true across
  the two excerpts but its only citation points to the data declaration, not the rendering code.
  Thus reference integrity passed, but citation sufficiency failed one of two facts.
- The model added a bookshelf analogy and comparison structure. It supplied no experiment.
  The analogy gets optional links across, though “genre” does not explain tools especially well.
  This is not a verified interactive lesson or evidence of alpha readiness.
- Cache-only API reopening returned identical facts and teaching, with zero new model calls.
  Playwright/Chromium crashed before the isolated production page rendered; desktop, mobile and
  interaction remain unverified in this run.

## Next
The follow-up candidate now asks for clause-by-clause support and requires the implementation
excerpt for behavior, alongside any declaration needed to support the same fact. The transport
test verifies both references survive into a single claim. Full API suite: 241 passed, 22 skipped;
focused Ruff passed. This tests the request and mapping, not model compliance.
Repeat only the same two-excerpt case after separate scoped approval. Grade both plain and
technical text against the cited ranges, checking conditional links and avoiding claims about
destination safety. If source grading passes, verify desktop/mobile rendering, depth switching,
source navigation and cache without another provider call.
