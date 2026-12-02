# Progress and handover

[plan-v2.md](plan-v2.md) defines the current product experience. The checkpoints below describe the underlying engineering features carried forward from the first release.

## V2 workspace

- Today opens with a project briefing, recent development, recommended walkthroughs, and concepts worth revisiting.
- Understand groups the project by functional responsibility and guides developers through feature entry points with cited source and simple or technical explanations.
- Changes reads public GitHub history and caches revision briefings. Indexed source excerpts are available for the indexed revision. Historical selections link to their original GitHub comparison.
- Knowledge presents concepts with source evidence, existing review states, and practice activity. Walkthroughs offer optional reflections and scoped questions. File browsing, the dependency graph, and direct search remain available under Advanced.
- V2 checks passed for lint, TypeScript, the production build, migration and 25 focused backend tests. The browser smoke test exercised Today, Understand, Changes and Knowledge on `pallets/itsdangerous`. Desktop and mobile layouts were visually inspected.
- Remote GitHub history is supported. Local working-tree changes are outside the imported workspace model. Generated briefings use the existing provider and fall back to indexed source when generation fails.

## Implemented

- Phase 0 and repository intelligence. The local FastAPI and Next.js workspaces use PostgreSQL and Alembic. A leased worker publishes GitHub snapshots atomically. The local CLI inspects committed Git objects. Python, JS, JSX, TS and TSX parsers produce source facts. The graph records static, inferred and unresolved relationships with evidence.
- Explorer. Users can import and re-index, track jobs, select a graph node, browse source at a pinned commit and follow evidence links. Deletion cascades through indexed data.
- Retrieval and concepts. Symbol-aware chunks support PostgreSQL keyword search and graph expansion. Local answers return source excerpts. Opt-in OpenAI-compatible models support semantic ranking and cited answers. Concept evidence and prerequisites use static syntax and graph evidence.
- Practice and retention. The Learn workspace generates assessments from supported source patterns. Objective rubrics evaluate attempts and preserve feedback, hint use, source evidence and review dates. The knowledge map reflects recorded mastery. Same-SHA re-indexing upgrades older snapshots using their stored source.
- Evaluation. The reproducible PostgreSQL benchmark reports graph label coverage, retrieval ranking and citation accuracy. [Measured results](docs/evaluation.md)

## Verification

- The backend suite passed 52 tests on Python 3.13 with PostgreSQL integration enabled. A fresh database passed Alembic upgrade through `0008`, the schema drift check, downgrade to base, and a second upgrade.
- Biome, strict TypeScript and the production Next.js build passed.
- Playwright exercised a live import of `pallets/itsdangerous`, graph rendering, source navigation, search, assessment submission and persisted evaluation. Desktop graph and practice views and the narrow source layout were visually inspected.
- GitHub Actions is configured. Verification ran locally.

## Remaining

- Gemini live verification returned two 3,072-dimensional embeddings and a valid JSON chat response. A live hybrid search returned three excerpts. The generated answer fell back to extractive citations on that run, so a source-grounded generated answer remains unverified. Provider tests also cover controlled responses.
- Assessment coverage depends on source syntax. Python supports the four first-release categories on recognized patterns. JS and TS support Explain and Defend on recognized patterns. Evaluation uses objective rubrics.
- P1 remains open, including incremental indexing, change recommendations, richer execution flows, project interviews and AI usage tracking. Advanced executable assessments remain P2.

The repository metadata was created under an earlier sandbox user. On this machine, use `git -c "safe.directory=E:/Coding/Github Projects/understood" status` if Git reports dubious ownership.
