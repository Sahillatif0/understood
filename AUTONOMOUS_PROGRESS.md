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

## Follow-up candidate
The follow-up candidate now asks for clause-by-clause support and requires the implementation
excerpt for behavior, alongside any declaration needed to support the same fact. The transport
test verifies both references survive into a single claim. Full API suite: 241 passed, 22 skipped;
focused Ruff passed. This tests the request and mapping, not model compliance.
## Second live run: the original citation gap closed
- Same pinned source and cold-cache path, new clause-level instruction. One more authorized
  physical call, no retries. HTTP 200, Groq GPT-OSS 120B Low, finish `stop`; 1,484 input,
  500 output (116 reasoning), 4,136 ms adapter and 5,356 ms endpoint. Total for the two
  new experiments: two calls; seven separate reserved slots untouched.
- All three facts used valid keys. Heading/profile link and conditional list markup were
  verified against their exact citations. The list now cites both its data and rendering.
  The third claim correctly cites the link target and referrer policy; `_blank` requests
  a new browsing context, usually a tab, rather than guaranteeing a tab for every browser.
  No analogy or experiment was authored. This is a source-backed explanation with a minor
  wording caveat, not an interactive-teaching pass.
- Cached reopening via the app returned identical content with zero new model calls.
  Sharing was restored and checked.
- Edge rendered the saved lesson at desktop and 390px. Keyboard step selection and the
  Simple/Detailed/Technical control passed, including retaining the active step. The mobile
  viewport did not overflow. Screenshots confirm the UI renders generic step cards. Source
  citations appeared, but the click verifier did not observe the expected file response;
  navigation remains unverified (not a confirmed app defect).

## Next
Inspect the source navigation state change rather than requiring a network response, then verify the actual target file and revision without provider egress.
For the next teaching-quality experiment, require one interaction that explains a source-backed
decision, such as toggling whether a project has a URL and predicting whether a link appears.
Do not promote this opt-in path or infer generalization from one fixture.
