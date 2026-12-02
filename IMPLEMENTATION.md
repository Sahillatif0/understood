# Implementation roadmap

[plan.md](plan.md) governs product scope. The first vertical slice goes from a real Git repository to a graph with inspectable source evidence. The project then extends that evidence through retrieval, assessment and scheduled review. This checkpoint ends after Phase 0 and tasks 1.1 and 1.2.

| Task | Depends on | Acceptance criteria |
| --- | --- | --- |
| 0.1 Scaffold API and web toolchains | — | Fresh locked installs, FastAPI health response, strict Next.js build, lint, formatting and tests in CI |
| 0.2 Create PostgreSQL configuration and migration | 0.1 | Compose publishes a loopback DB, migration round-trips, readiness reports connectivity |
| 0.3 Document contracts and data ownership | — | A contributor can implement the next worker and parser against defined interfaces |
| 1.1 Acquire and discover Git snapshots | 0.1 | Canonical GitHub import and trusted local import pin a SHA, respect limits and exclusions, and never execute repository code |
| 1.2 Define parser contracts and Python adapter | 1.1 | Fixture tests check stable symbol IDs, source ranges, imports and graceful syntax diagnostics |
| 1.3 Persist snapshots and durable job stages | 0.2, 1.1 | Retried and expired jobs recover. Readers see only published snapshots. Deletion removes associated data |
| 1.4 Add JS/TS parsers and resolve dependencies | 1.2 | JS, JSX, TS and TSX fixtures verify symbols, imports, exports and resolvable calls. Dynamic references stay unresolved |
| 1.5 Identify framework roles and build graphs | 1.3, 1.4 | Version-pinned edges carry evidence and provenance. Graph queries are bounded. Python and TS fixtures verify the repository-to-graph flow |
| 1.6 Expose repository and graph operations | 1.5 | Import, status, list, metadata, files, graph, re-index and deletion pass API integration tests |
| 2.1 Build repository management and explorer | 1.6 | Users can import, track progress, drill into a graph and navigate to source. Keyboard and narrow viewport checks pass |
| 3.1 Chunk code and index keyword search | 1.5 | Symbol-aware chunks preserve paths and ranges. Postgres search works without model access |
| 3.2 Add providers, fusion, answers and benchmarks | 3.1 | Vectors and fusion are version-scoped. Compare keyword, semantic, hybrid and graph-expanded runs. Validated answers link to source or report insufficient evidence |
| 3.3 Extract concepts and prerequisites | 3.2 | Deterministic evidence survives provider failure. Model evidence is validated against source and taxonomy |
| 4.1 Generate assessments | 3.3 | Explain, Predict, Debug and Defend questions use valid evidence. Expected answers and rubrics stay server-side before submission |
| 4.2 Evaluate attempts | 4.1 | Record rubric version, method, confidence and ambiguity. Submissions are idempotent and evaluator output is validated |
| 4.3 Build knowledge map and practice UX | 4.2 | Source evidence, prerequisites and outcomes are inspectable. Concepts start unassessed |
| 5.1 Add mastery and review scheduling | 4.2 | A documented scheduler updates once per finalized attempt. Practice and history show persisted evidence |
| 5.2 Add incremental indexing and change recommendations | 3.2, 5.1 | Reuse artifacts by content and tool/model version. Previous citations keep resolving |
| 6.1 Extend flow views and project interviews | 5.1 | Label static/inferred paths. Interview follow-ups and strengths use real evidence |
| 7.1 Verify and publish measured results | 2.1, 4.3, 5.1 | Fresh install and E2E import-to-review work. Benchmarks report actual accuracy, latency and limits. Document security, decisions, visuals and a case study |
| 7.2 Dogfood Understood | 7.1 | Import Understood, inspect the graph, navigate source, and demonstrate grounded explanations and questions |

## Technical risks

- Fetch and parse untrusted data under size and deadline limits. Avoid working-tree checkout, dependency installation and imported scripts. Do not log source.
- Python and JS/TS resolution differ. Preserve unresolved references, and keep framework inference and AI suggestions separate from verified edges.
- Job retries and re-indexing can overlap. Fence stale workers, publish atomically and preserve prior citations.
- Model responses can invent citations or follow repository instructions. Use typed outputs, evidence allowlists, context budgets and manually labeled benchmarks.
- Keep the initial application loopback-only. Hosted access requires authorization and workload isolation. External model access requires explicit source-sharing configuration.

See [architecture](docs/architecture.md) for persistence, API and pipeline contracts. Commit each small verified checkpoint on `main` using the workflow in [plan.md](plan.md).
