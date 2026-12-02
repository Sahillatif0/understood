# Engineering decisions

| Decision | Reason and trade-off |
| --- | --- |
| Keep the API and worker in one Python codebase | FastAPI owns the HTTP contract. A separate worker claims PostgreSQL jobs, so ingest latency stays outside requests without a second queue service. |
| Publish immutable versions by commit SHA | Source, graphs, citations and assessments refer to the same analyzed text. Re-indexing repairs missing projections from stored source and preserves version IDs. |
| Parse before retrieving | Python AST and Tree-sitter produce reproducible facts. Dependency resolution is conservative, so inferred calls and unresolved references carry distinct provenance. |
| Use PostgreSQL for retrieval | Full-text indexing supports local search. Optional exact cosine scoring over bounded candidates works on stock PostgreSQL. A vector index becomes relevant when larger corpora justify it. |
| Evaluate objective exercises locally | Closed rubrics can be replayed and tested. Unsupported patterns produce an actionable error. Open-ended scoring would need calibrated rubrics and model evaluation. |
| Derive review schedules from attempts | Successful unassisted practice uses 1, 3, 7, 14 and 30-day intervals. Incorrect answers reset the streak and hinted success retains it. Both cases schedule the next review in one day. |
