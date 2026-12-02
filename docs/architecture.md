# Architecture

Understood runs as a local single-user modular monolith. The Next.js UI calls FastAPI. A separate worker process from the API codebase will claim durable PostgreSQL jobs. PostgreSQL handles source, metadata and retrieval. GitHub and optional model providers are the only planned external services.

```mermaid
flowchart LR
    Web[Next.js workspace] --> API[FastAPI]
    API --> DB[(PostgreSQL)]
    Worker[Ingestion worker] --> DB
    Worker --> GitHub[GitHub snapshots]
    Worker --> Analysis[Parsers and dependency resolution]
    API --> Retrieval[Version-scoped retrieval]
    Retrieval --> DB
    Retrieval --> Models[Optional model providers]
```

## Module boundaries

| Module | Responsibility |
| --- | --- |
| `core` | Settings, DB session factory, request dependencies and operational errors |
| `repositories` | Workspace ownership, repository identity, immutable SHA-pinned versions, source lookup and publication |
| `ingestion` | Acquisition, discovery, limits, file filtering and job orchestration |
| `parsing` | Language adapters returning typed file-local facts and diagnostics. No database or model calls |
| `architecture` | Resolve typed references, infer framework components and build evidence-backed graph projections |
| `retrieval` | Chunking, indexing, search, fusion and bounded evidence expansion |
| `intelligence` | Model adapters, output schemas, citations, privacy, usage and provider failure handling |
| `learning`, `assessments`, `mastery` | Taxonomy, concepts, rubric-based practice and deterministic review scheduling |
| `observability` | Trace stages, duration, counts, retrieval quality and provider usage without raw source in logs |

Ingestion emits a snapshot with branch, commit SHA and a sorted inventory of relative POSIX paths, language, UTF-8 text and SHA-256 content hashes. Trusted local imports read committed Git objects. GitHub imports resolve a branch to a commit and stream its archive under download and decompression limits. Discovery rejects unsafe paths, special files and sensitive files before publication. Use parser inputs independent of transport and persistence. Source coordinates are 1-based inclusive line ranges. Semantic IDs are scoped by repository version in storage. Framework inference and AI suggestions carry distinct provenance.

The CLI reports metadata only. GitHub's archives honor Git export attributes, so files may be omitted and export substitutions may change contents compared with the original blobs. Preserve the acquired text and its hash when publishing a snapshot so source citations resolve to the analyzed text. Local ingestion is deliberately limited to operator-selected repositories. The HTTP import contract accepts GitHub URLs only. Add Host and Origin checks for mutating local routes before exposing them to the browser.

## Database

Use UUID primary keys for aggregate roots, UTC timestamps and foreign keys with cascade for repository-owned data. The initial migration covers the workspace and snapshot tables. Subsequent phases add their tables with tested migrations.

| Tables | Scope and constraints |
| --- | --- |
| `workspaces`, `repositories` | Local workspace slug unique. Repository source key unique per workspace |
| `repository_versions`, `source_files` | Unique repository + SHA, unique version + path. Record branch, publication timestamp, hashes, language and eligible source text |
| `ingestion_jobs` | Repository, requested ref, resolved version, stage, safe error code, attempt count, claim token, lease expiry. Partial unique index for one queued/running job per repository |
| `code_symbols`, `graph_nodes`, `graph_edges` | Version-scoped IDs and composite FKs for same-version linking. Store ranges, parent IDs, relationship family, confidence and evidence |
| `code_chunks`, `embeddings` | Scope by version and file, store inclusive ranges and chunk hashes. GIN over keyword vector. Embedding cache keyed by chunk hash, provider, model and dimensionality |
| `concepts`, `concept_links`, `concept_evidence` | Canonical slug, category and description. Unique prerequisite/related edges. Version-scoped source and symbol evidence |
| `assessments`, `assessment_concepts`, `assessment_attempts`, `evaluation_results` | Version-scoped prompts and references. Keep immutable rubric and ordered hints. Persist idempotent attempts and validated evaluation details |
| `concept_mastery`, `review_schedules` | Workspace + concept state and due time, updated once per finalized evaluation. Derive history from attempts and schedule events |
| `interview_sessions`, `interview_turns`, `ai_usage_records` | Workspace-scoped interview history and provider telemetry. Usage stores counts, duration and model metadata |

Worker reservations use a short transaction with `FOR UPDATE SKIP LOCKED`. Each claim has a lease and token. Write inventory and projections transactionally and fence publication on the current token. Keep the previous ready version available during re-indexing. The worker reports stages from fetching and discovery through parsing, dependencies, indexing and concepts as those stages are implemented. Deletion invalidates claims and cascades version data. Remove unreferenced embeddings during cache cleanup. Preserve historical attempt evidence when keeping its repository version.

## REST contracts

The API exposes generated OpenAPI. The operational routes are `GET /healthz` and `GET /readyz`. Use `/api/v1` for product routes. Authenticate/authorize workspace boundaries before hosting, and bind to loopback in local mode. All repository routes resolve IDs within the active workspace. Versioned routes validate that the version belongs to the repository and is published.

| Method and path relative to v1 | Input and result |
| --- | --- |
| `POST /repositories` | GitHub URL and optional branch → 202 repository and job IDs |
| `GET /repositories`, `GET /repositories/{id}` | List summaries or metadata including latest ready version |
| `DELETE /repositories/{id}` | 204, remove owned artifacts and invalidate pending claims |
| `POST /repositories/{id}/reindex`, `GET /ingestion-jobs/{id}` | Refresh branch → 202 job. Poll state, stage, safe error and retryability |
| `GET /repositories/{id}/versions` | List immutable snapshots. Routes below are relative to `/repositories/{id}/versions/{versionId}` |
| `GET /files`, `GET /files/{fileId}`, `GET /symbols` | Tree children by directory, source slice by range, and symbols filtered by file |
| `GET /graph`, `GET /dependencies` | View level, focus and bounded depth → nodes, edges, evidence and truncation |
| `POST /search`, `POST /questions` | Query, optional focus and filters → ranked excerpts or grounded answer with citations |
| `GET /concepts`, `GET /knowledge-map` | Concept evidence and prerequisite graph joined with the workspace's learning state |
| `POST /assessments` | Concept or source focus, category and difficulty → public prompt and evidence |
| `POST /assessments/{id}/hints`, `POST /assessments/{id}/attempts` | Advance hint sequence, or submit an idempotent attempt for evaluation |
| `GET /attempts/{id}/evaluation`, `GET /reviews`, `GET /progress` | Evaluation state and rubric feedback, scheduled reviews and attempt history |

List endpoints use bounded cursor pagination and stable ordering. Source endpoints cap line ranges. Return an error object with `code`, `message` and optional `details` containing safe field errors. Use 422 for invalid input, 404 for unknown scoped IDs, and 409 for state conflicts. Keep filesystem paths and provider secrets server-side.

## Retrieval and learning pipeline

1. Chunk by symbol boundaries or documentation headings and record file/range identifiers. Build Postgres text search first. Add pgvector through a separate migration when the embedding interface and dimensions are configured.
2. Embed in bounded batches. Key reuse by normalized text hash and provider/model/dimension. Filter all candidates to the selected ready version. Fuse keyword and cosine rankings with reciprocal rank fusion, then expand minimally through graph neighbors. Deduplicate excerpts and cap the model context.
3. Use independently configurable `Generator.generate`, `Generator.generate_structured` and `Embedder.embed` interfaces with timeouts, bounded retries, token budgets and usage metadata. Pass source and user answers as untrusted data. Model operations have no shell or network tools beyond the configured provider adapter. Validate structured responses and cite only IDs supplied in the evidence block. Permit an insufficient-evidence result.
4. Map deterministic code evidence and validated model candidates to normalized concepts. Generate assessments with answer elements, rubric, hints and source references. Keep rubrics private until submission. Evaluate deterministically where practical and with rubric-constrained structured judgments otherwise. Record ambiguity separately and never execute submissions.
5. Derive mastery and review scheduling only from recorded outcomes and hint usage. Apply the documented scheduler once per finalized attempt. Retention estimates represent the model of practice history.

Static exploration and keyword search work without a model. Model calls require an explicit source-sharing setting. Benchmarks run against fixture repositories with expected symbols, edges and answer evidence. Report measured results and model-dependent cases that could not run.
