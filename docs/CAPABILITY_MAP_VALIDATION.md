# Capability map: first implementation and verification

This implements the common source entry map from [the pipeline](GENERAL_TEACHING_PIPELINE.md).
Today and Understand use the same read-only snapshot endpoint. It combines screen/link
observations, Python API and Celery declarations, argparse commands and documented or
explicitly exported Python functions. Each entry carries a path, line and anchor digest.
It distinguishes a declaration from a verified capability. Expanding a screen reuses the
screen tour; supported Python handlers and functions reuse the source walkthrough. CLI flags
are declarations, not a demonstrated execution. The map does not infer authorization,
deployment URLs, or runtime effects from declarations.

## Observations through the real app

Local production build, API, PostgreSQL and Chromium; desktop 1280px and mobile 390px.
The pinned snapshots were read locally. No product-provider inference was permitted or
observed. Each map returned the same result on a second GET. No app writes, page errors,
or horizontal page overflow were observed in the checked flows.

| Snapshot | What was verified |
| --- | --- |
| Conduit `ee72eba4056392c95a27bc48d385d3f54ba38a18` | Found New Post, followed Article Title and Publish Article, and answered the POST /articles prediction. Repeated with the README withheld. |
| Flask tutorial `49943b5a94413a530761350f04e896f76e8d620e` | Tutorial `examples/tutorial` used as the project root with only its `flaskr` source indexed. Found GET / POST /create, read the title and body fields in its walkthrough, and opened the declaration in `flaskr/blog.py`. |
| Humanize `4816b4628454a575df508c6b4e2eecd6fe47803b` | Found naturalsize without needing a question, inspected its inputs and conditional steps, and opened `src/humanize/filesize.py`. |
| PyPA Installer `d8b9c446604811a3e3b2eec6d0223f51cd867a` | Found its command-line parser and --destdir, then opened `src/installer/__main__.py`. |
| Haqdaar `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f` | Found Add Family and its screen tour, then switched to the API group in the same map. Reported capped coverage; grouping does not establish a link between a given screen and endpoint. |
| Ghost Portal `b5463a17d9719f006b4f43ebea438e70aa82335e` | No supported entries. The UI explicitly directs the learner to source search instead of claiming the repo has no features. State-selected screens remain an open gap. |

API suite: 311 passed, 22 environment-dependent tests skipped in the regular local run.
The three new tests cover mixed Python surfaces (including a Celery declaration), anchor
identity, deterministic ordering, limits and abstention. Ruff passed. Web type check and
production build passed; lint reported two pre-existing CSS specificity warnings.

## Not established

The map has syntax-based coverage, not a complete inventory. Worker discovery has a synthetic
test only; it does not trace job delivery or timing. Unsupported frameworks, dynamic
registrations, deeper cross-boundary traces, role completeness and independent learner
comprehension remain open. The next work should use the same contract for state-selected
screens and verify worker discovery on a pinned real repository.

## Follow-up: state-selected screens

Portal’s pinned snapshot now exposes eight source-linked screen entries through the same
capability map. The detector requires an imported literal registry, a local lookup reaching
a JSX return, and a directly resolvable component export. It does not require a README or a
URL route. Dynamic registries and exports it cannot establish are left out; eight is not a
complete inventory.

On 390px and 1280px Chromium, opening **Sign in** showed the required **Email** field and
linked to the exact `signin` context event in `src/components/pages/SigninPage.js:39`. The
map also links the declaration in `src/pages.js` and the renderer in `PopupModal.js`. The
lesson does not claim a request was sent, a login link arrived, or the action was authorized.
The previous Conduit (including README withheld), Flask tutorial, Humanize, Installer and
Haqdaar browser flows still passed, with no browser write or provider call. The API suite
passed 314 tests with 22 environment-dependent skips; the production web build passed.
