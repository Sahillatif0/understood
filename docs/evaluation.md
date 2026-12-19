# Evaluation

The [benchmark](../benchmarks/evaluate.py) loads a six-file order-history fixture into the real graph projection and PostgreSQL retrieval pipeline. [Expected results](../benchmarks/expected.json) label symbol kinds, local relationships, unresolved references, framework evidence lines and relevant file paths. The fixture includes a FastAPI endpoint and a TypeScript client. Benchmark records are rolled back when the session closes.

## Reproduce

From the repository root, with Git, Docker and uv installed, run the following.

```shell
docker compose up -d --wait db
uv run --project apps/api --locked alembic -c apps/api/alembic.ini upgrade head
uv run --project apps/api --locked python benchmarks/evaluate.py
```

The script emits JSON with predicted and expected graph counts, mismatches, per-query results and measured latency. It exits with an error for static label mismatches. Fixture revision `3fc0e1036bb7189fe4668d88f3b9436103b3eff7` identifies the fixture by its paths and file hashes.

## Evaluate the current API checkout

Run the following from the repository root with the migrated database available.

```shell
uv run --project apps/api --locked python benchmarks/evaluate.py --project --runs 1
```

This offline run indexes Python files under `apps/api/app` as a temporary snapshot.
The [project labels](../benchmarks/project_expected.json) cover ten retrieval questions
including cross-file calls between routes, ingestion jobs and retrieval code. Separate
checks require clarification for a name with multiple definitions and no keyword
matches for an unsupported topic. The command exits unsuccessfully if either check
fails or returned excerpts do not match the source. It rejects `--with-model`.

Use the content hash printed as `fixture_revision` to compare like snapshots.
The checkout can change between runs, including uncommitted Python edits. Recall and
reciprocal rank measure retrieval for explicitly named symbols. They do not measure
the correctness of a generated answer or understanding of paraphrased questions.

One local run on snapshot `847ce13eb64e13a121b27b32d47e7e5acd8bcf76` indexed 94 Python
files and 1,147 chunks. All 30 returned citation slices matched. The two answerability
checks passed. Keyword retrieval achieved Recall@5 of 1.00 and MRR@5 of 0.90.
Graph expansion achieved 0.95 and 0.875 respectively. Its top five missed one
expected path for the question about `ask_source` and `answer_question`. The graph
strategy did not improve ranking on this set of named-symbol questions.

## Measured results

| Static check | Expected | Found | Precision | Recall |
| --- | ---: | ---: | ---: | ---: |
| Classes, functions and methods | 8 | 8 | 1.00 | 1.00 |
| Local import edges and inferred call edges | 4 | 4 | 1.00 | 1.00 |
| Unresolved references | 5 | 5 | 1.00 | 1.00 |
| Framework evidence | 1 | 1 | 1.00 | 1.00 |

Projection took 22.011 ms in this local run. Edge labels included the source file, line and provenance in addition to the relationship and endpoints.

| Retrieval strategy | Recall@5 | MRR@5 | p50 | p95 | Timed searches |
| --- | ---: | ---: | ---: | ---: | ---: |
| PostgreSQL keyword | 1.000 | 0.867 | 25.106 ms | 39.741 ms | 25 |
| Keyword with graph expansion | 1.000 | 0.867 | 49.527 ms | 67.039 ms | 25 |

Recall@5 counts distinct relevant paths represented in the first five excerpts. MRR@5 uses the position of the first relevant excerpt. The metrics average five annotated queries. Latency measures five runs of each query in a shared DB session and excludes workspace setup and chunk indexing. The 11 chunk rows occupied 5,512 bytes of PostgreSQL row data, excluding index and table allocation overhead.

All 15 citations returned by the extractive answer path matched their labeled source slices. One question with no evidence returned an insufficient-evidence result. Graph expansion changed the effective retrieval mode on one of five queries and left the measured quality scores unchanged.

## Model-dependent checks

Semantic lookup embeds at most 16 missing chunks per request. It scores all available
vectors in the selected scope in batches and retains only the best 40 candidates.
The search response reports usable and total chunks as `semantic_coverage.indexed`
and `semantic_coverage.total`. Ask includes the same figures in `diagnostics` when
semantic retrieval runs. A partial index can miss relevant code. Keyword-only searches
and provider failures have no coverage figures.

This run used PostgreSQL 17 and CPU-only local execution with no model configured for the run. Semantic retrieval, hybrid ranking with real vectors, generated-answer correctness and unsupported claims remain unmeasured here. Provider integration tests use controlled responses and check source-sharing opt-in and citation validation.

With a configured embedding provider and source sharing enabled, add `--with-model --runs 1` to run semantic, hybrid and graph-augmented hybrid comparisons. The script reports each query's effective mode so provider fallback is visible. The benchmark sends only its controlled fixture excerpts and query text to that configured provider.

This fixture checks known dependencies and source navigation. Its size and five queries limit the scope of conclusions about ranking quality and latency on larger repositories.
