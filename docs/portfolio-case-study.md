# Understood case study

Developers often inherit a repository with scattered documentation and no way to connect an unfamiliar concept to the code that uses it. Understood turns a public GitHub commit into a workspace for dependency exploration, source search and practice.

A leased PostgreSQL worker pins and indexes source without running it. Static adapters provide symbols, imports and source locations. The graph distinguishes verified syntax, inferred calls and unresolved relationships. Keyword search works locally, and an optional model can answer from retrieved excerpts. Evidence links always open the pinned source. Assessments use recognized source patterns and persisted rubrics, and evaluated attempts feed a review schedule.

The six-file benchmark matched all eight labeled symbols, four local relationships, five unresolved references and one framework evidence location. Across five labeled search queries, keyword and graph-expanded results both reached Recall@5 of 1.000 and MRR@5 of 0.867. All 15 measured extractive citations matched source. See the fixture, reproduction commands and timing data in the [evaluation report](evaluation.md).

The fixture is small, and live semantic and generated-answer metrics depend on a model endpoint. Framework and call coverage also depends on static evidence. Larger annotated repositories, incremental indexing and deeper execution-flow inspection are the next evaluation and product priorities.
