# V4.5 interactive teaching review

## What a learner sees

Today leads with one useful lesson or an approachable introduction. Understand pairs a practical explanation with an illustrated, selectable route through the implementation. Changes puts established behavior ahead of the diff. Knowledge keeps the concept atlas and offers practice grounded in the current project. Technical investigation and revision-specific source remain available without finishing a lesson.

The first browser review showed competing invitations on Today and clipped walkthrough stops on mobile. The first refinement gave the main lesson a single editorial entry and made stops wrap. A second review of the Director showed a duplicate map beneath the analogy and a playback button on a branching story. The revision integrates the analogy into the opening and offers autoplay only when explicit connections form the displayed linear path.

## Representative material and expectations

| Indexed subject        | What the lesson should teach                                                                                                                                                                                | Evidence and boundary                                                                                                                                                                                                                       |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Field Notes            | A note can still be in use or can be filed away. Sort named sample notes with the earlier or current rule and inspect the expression behind the chosen rule.                                                | Two controlled Git revisions of `notes.py`. The earlier predicate keeps archived notes and the later predicate keeps active notes. This is the list produced by that expression.                                                            |
| MyPortfolio `010aa3ac` | A project entry supplies the name, description and tools for a row. Think of an exhibition catalog where some entries include an address. Only entries with an address render a link.                       | The persisted compact mock cites `ProjectIndex.tsx:1–26` and `:28–53`. Its example filter is illustrative. The cited component cannot establish whether an external destination is online.                                                  |
| TuraVil `6e797542`     | The inquiry form collects the visitor's entries and passes them to a server action. Changing the presence of required settings illustrates whether the action stops or attempts a request after validation. | `src/app/contact/inquiry-form.tsx` calls the server action. `src/app/contact/actions.ts` validates input, returns an error if configuration is missing and attempts a POST otherwise. Static source cannot establish a particular delivery. |
| Understood `c836bef`   | Submitting an import can return a reference to work that continues later. Follow the API, persisted work and worker evidence.                                                                               | API response and enqueue code support acceptance. Shared job state supports an inferred handoff. Neither acceptance nor the retrieved HTTP test proves a specific import completed or a snapshot was published at a particular time.        |
| Workshop Ledger        | Start with three supplies and add a second pile. Changing that pile exposes the total before introducing aggregation.                                                                                       | Controlled `workshop/inventory.py` returns `sum(quantities)`. The names and values of the pictured supplies are examples.                                                                                                                   |
| Lantern Library        | Ask for a shelf by name. The route asks the catalog which books belong there. Choose the known-name or missing-name path. The missing-name path returns a message.                                          | Newly authored, separately indexed TypeScript evaluation fixture. `src/shelves.ts:4–8` and `src/catalog.ts:2–4`. The UI for a consumer is outside the evidence. The artwork and generated plan are explicit transport fixtures.             |

Lantern's recorded composition uses the analogy of a desk attendant and a card catalog. Its four selectable objects are a request, a catalog decision, a missing-shelf response and a book collection. The catalog exposes two separate paths. Simple explains each in everyday language. Detailed shows the handler and lookup behavior. Technical opens the pinned range. A separate sample exercise demonstrates that unchecked quantities contribute nothing to a total. The exercise is explicitly illustrative and the actual shelf route does not total values.

## Integration, limits and permissions

- The AI Teaching Director extends the existing contextual and scoped proposal request. Each requested answer can provide grounded claims and uncertainty, plus an optional storyboard, experiment or illustration brief. Story parts refer to validated claim indices and share the same citations across depths. The renderer accepts up to six objects and eight connections. The model chooses the objects and labels. Understood owns drawing, focus, timing, branching controls and source access.
- Directed questions use local graph and compiler retrieval without remote embeddings. Guided fallback trims unrelated hits where an unambiguous path can be established from existing relationships. The full technical evidence remains available. Production Director requests retain the configured provider's existing output limits, including the 650-token JSON-object ceiling of the compatible adapter. Whether it can reliably finish a rich composition is an open live question. The separate compact strict experiment remains unchanged.
- Experiments accept two to five named sample values. Supported operations are inclusive minimum filtering, stable value sorting, addition to each item, counting selected items and summing selected items. These authored experiments are illustrative. Existing deterministic exercises, including historical predicate comparisons and source-recognized setting checks, remain available. Richer independently verified execution models and authored misconception-specific assessments require additional work. Citation membership is checked offline and semantic correctness still requires source review.
- A malformed optional part is dropped independently. An invalid positive claim or citation still rejects the generated answer. The current technical workspace and generated-proposal provenance are preserved. Depth switches, diagram navigation, explanation reveal, reset and sample changes run locally. An identical directed question reopens its evidence- and provider-scoped cache. Previously validated proposal lessons at unchanged evidence remain usable.
- Configure a separate OpenAI developer API key through `UNDERSTOOD_IMAGE_API_KEY` and opt in with `UNDERSTOOD_ALLOW_IMAGE_GENERATION=true`. The default model is `gpt-image-2.5-flare`, with `gpt-image-2.5-sunburst` as the other supported configuration. Existing external sharing settings and repository permission both apply. The learner writes and explicitly approves the conceptual description. No repository source, hidden context or model draft is automatically copied into the request. Input checks reject obvious code, URLs and credential markers. They cannot detect every private detail a person could type. [Image API](https://developers.openai.com/api/reference/resources/images/methods/generate)
- The adapter requests one low-quality, 1024×1024 PNG and accepts bounded base64 image data. It never follows a provider-supplied link. It records duration, available usage and sanitized failures. The PNG is cached by revision, provider, model, style and reviewed description. An identical request is deduplicated. Media failure preserves the lesson and requires an explicit new click. Pricing and API organization verification are provider-dependent. [Model and pricing](https://developers.openai.com/api/docs/models/gpt-image-2.5-flare) · [Image generation guide](https://developers.openai.com/api/docs/guides/image-generation)

## Reproduce the offline review

Use the repository's locked API environment, available PostgreSQL and Chromium for the installed Python Playwright. Run the three fixture commands from the root in separate PowerShell terminals.

```powershell
$env:PYTHONPATH=(Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_fixture_server.py --lantern --port 18018 --output test-results/v45/fixtures
# Separate terminal with the same PYTHONPATH
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_fixture_server.py --lantern --director --port 18019 --output test-results/v45/director-fixtures
# Optional pinned replay, requiring the existing evaluation database and saved offline mock
& apps/api/.venv/Scripts/python.exe apps/web/tests/v45_pinned_replay.py --port 18016
```

Build and serve from `apps/web`. The route interposition in the Chromium scripts sends all calls to loopback fixture services. The pinned replay cannot generate a new answer. The Director fixture explicitly mocks both external transports.

```powershell
$env:UNDERSTOOD_API_ORIGIN='http://127.0.0.1:18018'
pnpm run build --webpack
pnpm run start --port 13025
```

In a root terminal, run:

```powershell
python -X utf8 apps/web/tests/v45_browser.py --refined --web http://127.0.0.1:13025 --projects http://127.0.0.1:18016 --portfolio-lesson --output test-results/v45/after-final
python -X utf8 apps/web/tests/v45_director_browser.py --output test-results/v45/director-final
python -X utf8 apps/web/tests/v4_teaching_smoke.py --web http://127.0.0.1:13025 --all-pages --adaptive --project-teaching --output test-results/v45/regression-final
```

The source-only pinned repositories can be recreated using the offline indexing commands in [V4 real-world results](V4_REAL_WORLD_RESULTS.md). Recreating the index does not recover the historical cache. Keep the saved mock and original isolated index to reproduce MyPortfolio's cache hit. The newly authored Lantern fixture is fully reproducible without either artifact.

## Verification and evidence

- The API suite passed 206 tests with 23 skips. The frontend Node suites passed eight tests. Ruff, focused Biome and the production Webpack build passed.
- Chromium rendered the three-depth Lantern storyboard and followed both alternatives by keyboard and pointer. Exact source opened the indexed handler with its early return. The illustrative totals and reasoning controls made zero additional calls. The same question reopened its cache. Illustration checks exercised offline failure, a successful PNG response and a cached response with zero new transport calls. Disabled consent, revoked consent and a cross-repository revision were rejected. The browser recorded five intentional endpoint POSTs for this scenario. The image transport handled two mocked attempts and the text transport handled one.
- The six-subject browser pass reached Field Notes' exact historical predicate, reopened the cached MyPortfolio mock, toggled the source-recognized TuraVil setting, explored Understood's workflow, changed Workshop Ledger's sample total and inspected Lantern's cross-file call. It made one endpoint POST to open the saved MyPortfolio mock and zero inference requests.
- The existing teaching smoke suite exercised saved practice, pause and resume, architecture access, implementation history, cross-file source navigation, reduced motion and responsive views down to 320 px. Index preparation used isolated fixtures and this verification did not repeat the external repository import lifecycle.
- The offline UnderstoodBench replay produced 240 policy measurements for the frozen 24 cases at a 900-token budget. Compiler development file and line recall were 77.27% and 74.31%, with 38.29% line precision. Held-out file and line recall were 45.83% and 34.78%, with 10.76% line precision. The held-out p95 was 1,089 ms in this run. These are retrieval measurements. The Director's real-model quality and M9 acceptance gates remain open.
- Baseline screenshots are in `test-results/v45/before/`. In the same directory tree, `after-final/` has the four page captures and representative journeys, `director-final/` has the authored-story and media captures, and `regression-final/` has the earlier-source and architecture checks. Motion recordings are WebM files in the respective output directories. These local artifacts are ignored by Git. [Compact mock evidence](V4_COMPACT_TEACHING_EXPERIMENT.md)

## Human evaluation and later live authorization

Use the existing [supervised V4 protocol](V4_BATCH_C_REVIEW.md#supervised-human-study). Before opening Understood, ask participants to explain what an inquiry recipient can know and what a missing shelf should do. Afterwards, ask them to describe the original behavior in their own words and predict a different example. Ask experienced engineers to locate the exact branch and revision without taking the guided lesson. Record time, requests for help, unsupported conclusions and transfer accuracy. No participants were evaluated.

Later, separately authorize up to two directed text requests using a selected configured provider and exact reviewed evidence. Use one real cross-file branch and one part-answerable historical or external-boundary subject. Freeze the outgoing request metadata and stop after the first infrastructure failure. Grade the authored explanation and actual interactive blocks for usefulness, factual grounding, scope, beginner accessibility and exact citations. Record requested and served model, usage, duration and physical calls. Authorize at most one independent image request only after reviewing the exact conceptual brief and account. Confirm response type, cost or usage when reported, semantic value and local reopening. Zero retries or embedding requests. The compact Groq experiment retains its separate one-request authorization requirement and the original seven reserved slots remain untouched.

The engineering workspace and offline-guided paths are suitable for supervised personal alpha. Live interactive teaching and optional artwork quality still need live verification. M8 independent indexing lifecycle and reduced-motion acceptance, M9 retrieval and real-model gates, broader generalization, and human learning evaluation remain release requirements.
