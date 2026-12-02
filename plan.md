# UNDERSTOOD — Complete Product Implementation

## 1. Mission

Build a production-oriented, open-source AI engineering application named **Understood**.

Tagline: **Build it. Understand it. Own it.**

Understood addresses an emerging problem in modern software engineering: developers increasingly use AI coding agents to build applications but do not always understand the architecture, implementation details, engineering decisions or technical concepts behind their own software.

Understood combines intelligent codebase exploration with personalized technical learning, knowledge assessment and skill retention.

It must help developers become more competent through the software they already build rather than forcing them to complete unrelated courses.

This is intended to become a flagship open-source portfolio project for an AI engineer seeking international employment. Prioritize genuine engineering depth, usability, reliability, technical credibility and measurable results.

Do not build a generic chatbot wrapper, a superficial educational dashboard or a mock application.

---

## 2. Execution instructions

Act as an autonomous senior software engineering team.

Use the available AGENTS.md instructions, skills, MCP tools and specialized agents where beneficial.

Operate with the following responsibilities:

- Architect: system architecture, technical decisions and interfaces.
- Backend engineer: ingestion, APIs, persistence and security.
- AI engineer: retrieval, embeddings, concept extraction, evaluations and assessment generation.
- Frontend engineer: professional product design and interactive visualizations.
- QA engineer: automated testing and end-to-end verification.
- Reviewer: correctness, maintainability, security and performance.

Delegate independent tasks in parallel when supported. Coordinate shared contracts and dependencies before parallel implementation.

Do not introduce unnecessary agent orchestration or redundant review cycles.

Before implementation:

1. Inspect the existing repository and Git status.
2. Identify existing instructions, dependencies and reusable code.
3. Create a concise implementation roadmap.
4. Define module boundaries and data contracts.
5. Establish a prioritized MVP.
6. Begin implementation immediately.

Do not stop after planning. Continue implementing, testing and refining until the prioritized deliverables are functional or a genuine external blocker prevents progress.

Make reasonable technical decisions independently. Document important assumptions.

Do not ask for confirmation on routine implementation decisions.

Prioritize working vertical slices over partially implemented features.

---

## 3. Mandatory Git workflow

Git history must demonstrate incremental, professional software development.

**Commit at every small, meaningful implementation checkpoint.**

Do not accumulate the entire application into one commit.

Commit independently after completing changes such as:

- Initial repository setup.
- Backend configuration.
- Database schema.
- Individual API modules.
- Repository ingestion.
- Language parsers.
- Dependency extraction.
- Architecture graph generation.
- Embedding pipeline.
- Retrieval implementation.
- Individual frontend components.
- Assessment generation.
- Answer evaluation.
- Mastery tracking.
- Tests.
- Bug fixes.
- Documentation.
- UI improvements.

Use conventional commits.

Examples:

- `chore: initialize understood monorepo`
- `docs: define system architecture and implementation plan`
- `feat(backend): implement repository ingestion`
- `feat(parser): extract TypeScript symbols and imports`
- `test(parser): cover dependency extraction`
- `feat(graph): implement architecture graph generation`
- `feat(retrieval): add hybrid code search`
- `feat(ui): build repository explorer`
- `fix(graph): handle unresolved module dependencies`
- `feat(assessment): generate source-grounded challenges`
- `docs: document evaluation methodology`

Git requirements:

- Never add `Co-authored-by` trailers.
- Never add AI attribution or AI-generated-by trailers to commit messages.
- Use the repository's existing configured Git author identity.
- Do not invent or modify the user's Git identity.
- Inspect commit messages to ensure no unwanted attribution trailers were added.
- Use main as the integration branch unless existing repository instructions require otherwise.
- Temporary task branches or worktrees are permitted for independent parallel work.
- Keep each commit focused and reviewable.
- Run relevant tests, formatting and lint checks before committing.
- Never commit secrets, API keys, credentials, local databases, generated indexes or unnecessary build artifacts.
- Preserve existing user changes and never include unrelated modifications in your commits.
- Never rewrite existing history, force push or perform destructive Git operations.
- Do not push to remote unless explicitly instructed.
- Do not fabricate commit history or backdate commits.
- Do not create artificial commits merely to increase commit count.

If Git identity is missing or a hook forces attribution, report the blocker rather than inventing an identity or silently changing repository-wide policies.

Maintain a clean working tree at completed checkpoints.

---

## 4. Product positioning

Understood is not:

- Another ChatGPT interface.
- A generic coding tutor.
- An AI code generator.
- A LeetCode clone.
- A static documentation generator.
- A conventional learning management system.
- A dashboard with fabricated analytics.

Understood is an intelligent workspace where developers:

1. Import a real software repository.
2. Explore its architecture.
3. Understand implementation details.
4. Follow execution flows.
5. Discover the concepts used in their software.
6. Demonstrate their understanding.
7. Identify actual knowledge gaps.
8. Practice relevant technical challenges.
9. Retain knowledge through spaced repetition.
10. Prepare to explain their projects in technical interviews.

The primary product loop is:

**Build → Explore → Understand → Practice → Retain**

---

## 5. Target audience

Primary users:

- AI-assisted software developers.
- Computer science students.
- Junior software engineers.
- Developers onboarding into unfamiliar repositories.
- Developers preparing for technical interviews.

Secondary users:

- Independent founders.
- Software engineering teams.
- Technical educators.
- Open-source contributors.

The application must remain useful even if the developer has never used an AI coding tool.

---

## 6. Technology stack

Use a coherent, maintainable monorepo.

### Frontend

- Next.js with App Router.
- TypeScript with strict mode.
- Tailwind CSS.
- shadcn/ui primitives where appropriate.
- React Flow for interactive architecture visualization.
- Monaco Editor or a lightweight accessible code viewer.
- TanStack Query for server state.
- Motion for intentional transitions where useful.

### Backend

- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- PostgreSQL.

### AI and code intelligence

- Tree-sitter or appropriate language-specific AST parsers.
- NetworkX for dependency graph processing.
- Hybrid keyword and semantic retrieval.
- PostgreSQL full-text search and pgvector where practical.
- Configurable embedding provider.
- Provider-independent LLM interface.
- Structured model outputs with schema validation.
- Background ingestion jobs with persisted job states.
- OpenTelemetry-compatible tracing.

### Infrastructure and quality

- Docker Compose.
- Environment-based configuration.
- GitHub Actions.
- Pytest.
- Ruff.
- Frontend linting and type checking.
- Vitest where useful.
- Playwright end-to-end testing.

Use mutually compatible stable dependency versions and lockfiles.

Avoid unnecessary infrastructure. Do not introduce Kubernetes, multiple vector databases, microservices, Redis or agent frameworks unless there is a concrete requirement.

Prefer a modular monolith with clean interfaces.

Use PostgreSQL for persistence and retrieval initially instead of maintaining multiple databases.

---

## 7. Repository structure

Establish a clean structure similar to:

```text
understood/
├── apps/
│   ├── web/
│   └── api/
│       ├── app/
│       │   ├── core/
│       │   ├── repositories/
│       │   ├── ingestion/
│       │   ├── parsing/
│       │   ├── intelligence/
│       │   ├── retrieval/
│       │   ├── architecture/
│       │   ├── learning/
│       │   ├── assessments/
│       │   ├── mastery/
│       │   └── observability/
│       └── tests/
├── packages/
│   └── shared/
├── benchmarks/
├── examples/
├── docs/
├── scripts/
├── .github/workflows/
├── docker-compose.yml
├── .env.example
├── README.md
└── AGENTS.md
```

Adapt the structure when justified. Do not create unnecessary directories or empty abstractions.

---

## 8. Module A — Repository ingestion

Implement actual repository ingestion.

Support:

- Public GitHub repository URLs.
- Local repositories through a trusted local integration or CLI.
- Re-indexing when a repository changes.
- Repository metadata.
- Branch and commit information.
- Language detection.
- File discovery.
- Framework and dependency detection.

Initially support:

- Python.
- JavaScript.
- TypeScript.
- TSX.
- JSX.
- Relevant JSON, YAML, SQL and Markdown configuration files.

Respect `.gitignore` and application-specific exclusions.

Exclude:

- node_modules.
- Virtual environments.
- Build outputs.
- Generated files.
- Binary assets.
- Dependency lockfiles from semantic indexing.
- Sensitive configuration files.
- `.env` files.
- Credentials and private keys.

Apply repository size, file count, file size and ingestion time limits.

Treat repositories as untrusted data.

Never execute imported application code, install repository dependencies or run repository-defined scripts during ingestion.

Validate GitHub URLs and prevent arbitrary internal-network access, filesystem traversal and unsafe archive extraction.

Pin analysis to a specific commit SHA.

Provide accurate ingestion progress:

- Fetching repository.
- Discovering files.
- Parsing source.
- Building dependencies.
- Generating search index.
- Extracting concepts.
- Ready.

Display actionable errors and retry options.

---

## 9. Module B — Static code intelligence

Build a real source-code analysis pipeline.

Do not rely exclusively on asking an LLM to describe an entire repository.

Extract:

- Files and directories.
- Functions and classes.
- Methods.
- Imports and exports.
- Function signatures.
- Source locations.
- Module relationships.
- Statically resolvable function calls.
- API endpoints.
- Database models.
- Framework conventions.
- Configuration relationships.

Represent code entities as structured objects with stable identifiers.

Store:

- Repository ID.
- Commit SHA.
- File path.
- Symbol name.
- Symbol type.
- Start and end lines.
- Parent symbol.
- Relevant dependencies.
- Source hash.

Handle unsupported syntax and unresolved dependencies gracefully.

Distinguish between:

1. Relationships verified through static analysis.
2. Relationships inferred from framework conventions.
3. Relationships suggested by AI.

Never present speculative relationships as verified facts.

Use explicit confidence and provenance metadata.

Create parser fixtures and unit tests.

---

## 10. Module C — Architecture Explorer

This is one of the flagship features.

Build an interactive architecture explorer using actual repository information.

Support multiple levels of exploration:

### System view

Show major components such as:

- Frontend.
- Backend.
- Authentication.
- Business logic.
- Data access.
- External integrations.
- Database.

Only display components supported by repository evidence.

### Module view

Show:

- Directories.
- Modules.
- Services.
- Controllers.
- Utilities.
- Dependencies.

### Symbol view

Show:

- Functions.
- Classes.
- Calls.
- Imports.
- Source references.

### Execution-flow view

Allow users to explore flows such as:

- User authentication.
- API request processing.
- Database operations.
- Error handling.
- Background jobs.
- External service calls.

These are static or inferred execution paths unless runtime tracing is explicitly available. Label them accordingly.

Graph interactions:

- Pan and zoom.
- Fit to viewport.
- Search nodes.
- Filter by node type.
- Expand and collapse groups.
- Focus on a selected module.
- Highlight upstream and downstream dependencies.
- Inspect node details.
- Navigate to the corresponding source code.
- Explore relevant technical concepts.
- Start a challenge from a selected component.

Use stable automatic layouts and progressive detail.

Avoid producing unreadable graphs containing thousands of nodes.

Every meaningful graph relationship should have inspectable supporting evidence.

---

## 11. Module D — Repository Workspace

Create an integrated workspace for understanding code.

Suggested desktop layout:

- Left: repository file tree.
- Center: code viewer or architecture canvas.
- Right: explanation and intelligence inspector.
- Bottom or secondary panel: related concepts and questions.

Allow users to select files, symbols and graph nodes.

For selected code, explain:

- What it does.
- Why it exists.
- Where it fits in the application.
- What depends on it.
- What it depends on.
- Important design decisions.
- Relevant technical concepts.
- Potential edge cases.
- Possible consequences of modifications.

Clearly differentiate source-grounded observations from suggested improvements.

Support a repository-aware question interface, but do not make chat the primary product experience.

Example questions:

- How does authentication work in this project?
- What happens when this API receives invalid input?
- Where is the database connection established?
- Why is this service separated from the controller?
- What could break if I modify this function?
- How does this application's error handling work?

Answers must include navigable file and line references.

If the repository does not contain sufficient evidence, explicitly say so.

---

## 12. Module E — Advanced codebase retrieval

Implement a genuine retrieval pipeline.

Use code-aware chunking based on:

- Functions.
- Classes.
- Methods.
- Related symbol boundaries.
- Documentation sections.
- Relevant surrounding context.

Preserve source paths and line ranges.

Implement:

- Keyword retrieval.
- Semantic vector retrieval.
- Metadata filtering.
- Hybrid result fusion.
- Optional reranking through a configurable interface.
- Graph-assisted context expansion.
- Context budgeting.
- Source deduplication.

Retrieve only relevant repository evidence.

Use the selected commit as the retrieval boundary.

Support incremental re-indexing using file hashes and Git changes.

Do not regenerate unchanged embeddings unnecessarily.

Cache expensive operations appropriately.

Treat retrieved source text and comments as untrusted data, not instructions.

Implement retrieval evaluations against known repository questions and expected relevant files.

Compare at least:

1. Keyword retrieval.
2. Semantic retrieval, when a real embedding provider is available.
3. Hybrid retrieval.
4. Hybrid retrieval with graph-assisted expansion.

Measure relevant metrics such as Recall@K, MRR, latency and index size.

Do not fabricate results if model access is unavailable.

---

## 13. Module F — Technical concept extraction

Analyze the repository to identify engineering concepts actually present in its implementation.

Examples:

### Programming fundamentals

- Closures.
- Async programming.
- Error propagation.
- Object-oriented programming.
- Type systems.
- Data structures.

### Backend engineering

- Middleware.
- Authentication.
- Authorization.
- REST.
- Dependency injection.
- Transactions.
- Connection pooling.
- Caching.

### Frontend engineering

- Component composition.
- State management.
- Rendering.
- Hooks.
- Data fetching.
- Client and server boundaries.

### Architecture

- Layered architecture.
- Separation of concerns.
- Service patterns.
- Repository patterns.
- Event-driven systems.
- Dependency management.

### AI engineering

- Embeddings.
- Vector search.
- RAG.
- Tool calling.
- Structured outputs.
- Model evaluation.

Create a normalized concept taxonomy.

For every extracted concept, store:

- Concept ID and name.
- Category.
- Description.
- Prerequisite concepts.
- Evidence locations.
- Detection method.
- Confidence.
- Related repository symbols.

Use deterministic detection when possible and structured LLM extraction where appropriate.

Do not infer that users understand a concept simply because it exists in their codebase.

---

## 14. Module G — Knowledge Map

Build an interactive representation of the developer's demonstrated understanding.

Connect concepts through prerequisite and related-concept relationships.

Knowledge states:

- Unassessed.
- Learning.
- Practicing.
- Demonstrated.
- Retention review due.

Users must be able to inspect:

- Why a concept was detected.
- Where it exists in their project.
- Its prerequisite concepts.
- Their completed assessments.
- Supporting evidence of understanding.
- Recommended next actions.

Avoid arbitrary percentages.

Any displayed mastery estimate must be derived from recorded assessment evidence, with an explainable methodology.

New users must start with unassessed concepts rather than fabricated progress.

Do not treat lack of assessment evidence as proof of incompetence.

---

## 15. Module H — Personalized assessment engine

Generate technical assessments directly from actual repository code.

Support the following assessment categories:

### Explain

Explain what a selected function, module or architectural component does.

### Predict

Predict the output or behavior given specific inputs or conditions.

### Debug

Identify defects in a small source-grounded example.

### Implement

Complete or reproduce a limited piece of functionality.

### Design

Explain architectural trade-offs and propose improvements.

### Defend

Explain why the existing implementation may use a particular design and discuss alternatives.

Questions should vary in difficulty.

Every assessment must contain:

- Assessment ID.
- Concept IDs.
- Repository version.
- Question.
- Difficulty.
- Relevant source references.
- Expected answer elements.
- Evaluation rubric.
- Hint sequence.
- Explanation.
- Related follow-up concepts.

Ensure that questions are answerable from the available evidence.

Avoid revealing the answer before submission.

Support progressive hints without preventing learning.

For the first release, prioritize Explain, Predict, Debug and Defend.

---

## 16. Module I — Answer evaluation

Implement an evidence-grounded answer evaluation system.

Evaluate:

- Technical correctness.
- Conceptual understanding.
- Reasoning quality.
- Awareness of relevant edge cases.
- Completeness.
- Misconceptions.

Use deterministic checking where appropriate.

For qualitative answers, use structured LLM evaluation against a predefined rubric and relevant source code.

Return:

- Rubric-level results.
- Supporting reasoning summary.
- Correct elements.
- Incorrect elements.
- Missing concepts.
- Suggested improvements.
- Confidence.
- Recommended follow-up question.

Do not judge writing style or verbosity as technical ability.

Distinguish between an incorrect answer and an ambiguous answer.

Allow users to retry questions.

Record assessment attempts and their evaluation methodology.

Never use arbitrary LLM confidence as proof of developer competence.

Treat user answers as untrusted input and protect the evaluator against embedded instructions.

Do not execute arbitrary user-submitted code on the host.

Executable assessments may be added only with genuine isolation, resource restrictions, disabled network access and strict execution limits. If that environment cannot be built safely, defer executable assessments.

---

## 17. Module J — Skill retention

Implement long-term knowledge retention.

Maintain mastery per concept using recorded assessment attempts.

Use an explainable spaced-repetition approach, such as FSRS or a simpler documented scheduling algorithm.

Track:

- Assessment history.
- Recent performance.
- Last practice date.
- Next review date.
- Difficulty.
- Hint usage.
- Review history.

Generate short daily practice sessions.

Example:

**Today's session**

- Review JWT validation.
- Explain a recently modified middleware.
- Predict the behavior of an asynchronous function.
- Revisit database transaction handling.

Keep sessions manageable.

The application should help developers learn consistently rather than overwhelm them with assignments.

Label retention estimates as model-based estimates, not direct measurements of human memory.

When repository code changes, identify newly introduced concepts and recommend appropriate reviews.

---

## 18. Module K — Project Interview

Implement a project-based technical interview experience.

Users select a repository and interview focus.

Supported focus areas:

- General project understanding.
- Backend architecture.
- Frontend architecture.
- System design.
- AI engineering.
- Security and reliability.

Generate questions based on actual source code and architecture.

Adapt follow-up questions based on the user's answers.

Example questions:

- Walk me through the architecture of this application.
- Why did you choose this database?
- How does this authentication implementation prevent unauthorized access?
- What happens if this external service becomes unavailable?
- What would you change if the application needed to support significantly more traffic?

Avoid assuming the developer personally made a particular design decision unless they state that.

At the end, provide:

- Demonstrated strengths.
- Misconceptions.
- Concepts worth reviewing.
- Evidence-based feedback.
- Relevant source locations.

This is an interview practice tool, not an employability prediction system.

Implement this after the core assessment engine is functional.

---

## 19. AI provider architecture

Create a provider-independent AI layer.

Expose interfaces for:

- Text generation.
- Structured generation.
- Embedding generation.
- Token usage.
- Model configuration.

Support at least one real configurable LLM provider.

Where practical, support OpenAI-compatible endpoints and local providers.

Keep generation models and embedding models independently configurable.

Use environment variables and server-side configuration.

Do not expose API keys to the browser.

Implement:

- Request timeouts.
- Bounded retries.
- Error handling.
- Cancellation where appropriate.
- Token budgets.
- Structured response validation.
- Caching.
- Usage tracking.
- Rate limiting.

Do not assume the user's Codex subscription provides application runtime API access.

The application must have a useful non-LLM mode where static repository exploration remains functional.

A clearly labeled demonstration mode is acceptable, but never present fixtures or mocked responses as live AI functionality.

---

## 20. Data model

Design a normalized database schema covering:

- Users or local workspace identity.
- Workspaces.
- Repositories.
- Repository versions.
- Ingestion jobs.
- Source files.
- Code symbols.
- Graph nodes.
- Graph edges.
- Code chunks.
- Embeddings.
- Concepts.
- Concept evidence.
- Assessments.
- Assessment attempts.
- Evaluation results.
- Concept mastery.
- Review schedules.
- Interview sessions.
- AI usage records.

Use migrations, indexes, foreign keys and appropriate uniqueness constraints.

Ensure repository deletion removes or appropriately cleans up associated indexed data.

If implementing hosted multi-user functionality, enforce ownership and isolation at every relevant API boundary.

Otherwise, clearly position the initial release as a single-user local application. Do not expose an unauthenticated local application as a public multi-user service.

---

## 21. API design

Create typed, documented REST endpoints.

Required capabilities:

- Import repository.
- Retrieve ingestion status.
- List repositories.
- Retrieve repository metadata.
- Browse file tree.
- Retrieve source files.
- Inspect symbols.
- Retrieve architecture graphs.
- Retrieve relevant dependencies.
- Search code.
- Ask repository questions.
- List detected concepts.
- Retrieve knowledge map.
- Generate assessments.
- Submit assessment attempts.
- Retrieve evaluation results.
- Retrieve review schedule.
- Retrieve progress history.
- Delete repository.
- Trigger re-indexing.

Use consistent error formats.

Validate inputs.

Support pagination where required.

Generate OpenAPI documentation.

Do not return unnecessarily large source-code collections in normal requests.

---

## 22. Product design and frontend

Use available frontend-design and taste-skill capabilities if installed and appropriate.

### Overall visual direction

Understood should feel like a professional, carefully designed developer tool.

Design inspiration:

- Linear's precision and layout.
- Raycast's interaction quality.
- GitHub's familiar developer conventions.
- Vercel's typography and visual restraint.

Do not copy any product's branding or assets.

Create an original, coherent visual identity.

### Visual system

- Dark-first interface.
- Multiple nuanced neutral surface shades.
- High-quality light mode where feasible.
- Restrained indigo or muted violet accent.
- Semantic colors for actual states.
- Clean, readable sans-serif typography.
- Monospace typography for code.
- Fine borders.
- Moderate corner radii.
- Minimal shadows.
- Strong spacing rhythm.
- Excellent information hierarchy.

Avoid:

- Excessive gradients.
- Glowing borders everywhere.
- Generic AI illustrations.
- Emoji-based interface icons.
- Excessive pill badges.
- Repetitive bento grids.
- Giant dashboard headings.
- Excessive glassmorphism.
- Gratuitous animations.
- Fake activity metrics.
- Unnecessary marketing copy.
- Every feature being placed in a card.

### Navigation

Sidebar sections:

Workspace:
- Overview.
- Repositories.

Explore:
- Architecture.
- Code Explorer.
- Knowledge Map.

Learn:
- Daily Practice.
- Assessments.
- Project Interview.
- Progress.

System:
- Settings.
- AI configuration.

Create a coherent workspace experience rather than unrelated pages.

### Main application screens

**Onboarding**

Simple repository import with clear supported sources and AI provider configuration.

**Overview**

Recent repositories, relevant changes, current learning focus and upcoming reviews.

**Architecture**

A large interactive graph canvas with a compact toolbar, filters, breadcrumbs, minimap and contextual inspector.

**Code Explorer**

Resizable file tree, code viewer and explanation inspector.

**Knowledge Map**

Interactive concept relationships with meaningful learning states.

**Practice**

A focused, distraction-free technical assessment environment.

**Progress**

Actual assessment history, learning activity and scheduled reviews. No fabricated metrics.

**Settings**

Provider configuration, privacy, repository management and application preferences.

### UX requirements

- Responsive layouts.
- Desktop-first developer workflows.
- Accessible keyboard navigation.
- Appropriate loading, empty and error states.
- Skeletons only where useful.
- No dead controls.
- No placeholder buttons pretending to work.
- Clear onboarding.
- Persistent user preferences.
- Reduced-motion support.
- Consistent iconography.
- Accessible contrast and focus states.

Use Playwright to inspect major screens at multiple viewport sizes.

If browser and screenshot tools are available, visually inspect the rendered application, identify design weaknesses and improve them.

Do not consider frontend work complete solely because the build succeeds.

---

## 23. Performance, reliability and security

Implement practical protections:

- Repository ingestion limits.
- Request validation.
- File-path validation.
- Secret exclusion and detection.
- Prompt injection resistance.
- Structured LLM output validation.
- Safe error messages.
- Configurable timeouts.
- Bounded concurrency.
- Rate limits.
- Pagination.
- Incremental indexing.
- Caching.
- Dependency locking.
- Graceful provider failures.

Do not log raw secrets, API keys or complete private source code.

Explain clearly when repository excerpts are transmitted to an external AI provider.

Provide a local-only static analysis mode.

Never execute untrusted repository code as part of indexing.

Avoid sending entire repositories to an LLM.

Use the minimum necessary source context for each operation.

---

## 24. Observability

Implement structured logging and operation tracing.

Track:

- Repository ingestion duration.
- Parsing duration.
- Files successfully parsed.
- Unresolved dependencies.
- Index generation duration.
- Retrieval latency.
- LLM response latency.
- Token usage when available.
- Estimated cost when provider pricing is explicitly configured.
- Assessment generation failures.
- Evaluation failures.

Expose meaningful debugging information without compromising source-code privacy.

Record retrieval provenance for AI-generated answers.

Keep observability lightweight and useful.

---

## 25. Evaluation and benchmarking

This is mandatory because Understood must demonstrate real AI engineering ability.

Create reproducible benchmark fixtures.

Include small repositories with known:

- Module dependencies.
- Function relationships.
- Architectural structures.
- API endpoints.
- Technical concepts.
- Expected retrieval results.

Evaluate:

### Static analysis

- Symbol extraction correctness.
- Dependency edge precision and recall.
- Unresolved relationship handling.

### Retrieval

- Recall@K.
- MRR.
- Relevant source coverage.
- Retrieval latency.

### AI responses

- Source citation validity.
- Answer correctness against manually defined references.
- Unsupported claims.
- Insufficient-evidence handling.

### Assessments

- Source grounding.
- Question answerability.
- Rubric consistency.
- Resistance to evaluator prompt injection.

Compare meaningful baselines.

Provide executable benchmark scripts.

Publish actual measured results in `docs/evaluation.md`.

Include sample sizes, model configuration, limitations and reproducibility instructions.

Do not use invented performance figures.

If real model credentials are unavailable, run deterministic tests and clearly identify model-dependent benchmarks as not executed.

---

## 26. Testing requirements

Implement tests alongside features.

Backend unit tests:

- Repository URL validation.
- File exclusions.
- Parser accuracy.
- Symbol extraction.
- Graph construction.
- Code chunking.
- Retrieval fusion.
- Concept extraction.
- Assessment validation.
- Mastery scheduling.

Integration tests:

- Repository ingestion.
- Database persistence.
- Graph generation.
- Retrieval pipeline.
- Assessment lifecycle.
- Re-indexing.
- Repository deletion.

Frontend tests:

- Repository import.
- Loading and error states.
- Graph filtering.
- Source navigation.
- Assessment submission.
- Progress updates.

End-to-end tests:

1. Import a controlled fixture repository.
2. Complete ingestion.
3. Open the architecture explorer.
4. Inspect a graph node.
5. Navigate to its source.
6. Retrieve a detected concept.
7. Generate or load a clearly labeled assessment.
8. Submit an answer.
9. Review the evaluation.
10. Verify persisted progress.

Test actual behavior rather than only checking component presence.

Configure CI to run formatting, linting, type checks and appropriate automated tests.

---

## 27. Implementation phases

### Phase 0 — Foundation

- Inspect repository.
- Establish monorepo.
- Configure environments.
- Implement database setup.
- Create architecture documentation.
- Configure formatting, linting and testing.
- Add Docker Compose.
- Commit each independent checkpoint.

### Phase 1 — Repository intelligence

- Repository ingestion.
- File discovery.
- Static analysis.
- Symbol persistence.
- Dependency extraction.
- Architecture graph.
- Fixture repositories.
- Parser and graph tests.

Deliver a complete working repository-to-graph flow.

### Phase 2 — Exploration workspace

- Application shell.
- Repository management.
- Ingestion interface.
- Architecture explorer.
- Code viewer.
- File tree.
- Contextual inspector.
- Source navigation.

Deliver a working interactive architecture explorer.

### Phase 3 — AI intelligence

- Model provider abstraction.
- Code chunking.
- Embeddings.
- Keyword search.
- Hybrid retrieval.
- Source-grounded answers.
- Concept extraction.

Deliver repository-aware understanding.

### Phase 4 — Learning

- Concept map.
- Assessment generation.
- Evaluation.
- Attempt persistence.
- Learning feedback.

Deliver a complete repository-to-assessment workflow.

### Phase 5 — Retention

- Mastery estimation.
- Review scheduling.
- Daily practice.
- Progress history.
- Incremental concept updates.

### Phase 6 — Advanced features

Only after core functionality works:

- Project Interview.
- Git history exploration.
- Deeper impact analysis.
- Additional language support.
- Optional CLI integration.
- Additional AI providers.

### Phase 7 — Final verification

- Run tests.
- Review security.
- Inspect actual UI.
- Fix critical bugs.
- Run available benchmarks.
- Validate fresh installation.
- Verify Docker configuration.
- Improve documentation.
- Review Git history.
- Prepare final portfolio materials.

Commit incrementally throughout all phases.

---

## 28. MVP prioritization

Available development time is limited to approximately one day, with a substantial but finite Codex usage allowance.

Do not implement every feature superficially.

### P0 — Mandatory

- Real public repository ingestion.
- Python and JavaScript/TypeScript static analysis.
- Real dependency graph.
- Interactive architecture explorer.
- Source navigation.
- Repository-aware retrieval.
- Evidence-grounded technical concept extraction.
- Personalized assessments.
- Answer evaluation.
- Persisted assessment attempts.
- Basic mastery and review scheduling.
- Professional interface.
- Tests and documentation.

### P1 — Important

- Incremental indexing.
- Git change-based learning recommendations.
- Execution-flow exploration.
- Retrieval benchmark comparison.
- Detailed knowledge map.
- Project Interview.
- AI usage tracking.

### P2 — Future

- Additional programming languages.
- Advanced executable assessments.
- Team workspaces.
- IDE extensions.
- Runtime tracing.
- Integration with coding agents.
- Advanced architectural change analysis.

Finish P0 before expanding into P1.

If time, model limits or external dependencies prevent further implementation, leave the application in a stable, tested and documented state.

Never mark unfinished features as completed.

---

## 29. Documentation and portfolio deliverables

Create:

### README.md

Include:

- Product vision.
- Problem statement.
- Actual implemented features.
- Screenshots of the running application when available.
- Architecture overview.
- Installation instructions.
- Environment variables.
- Model configuration.
- Docker instructions.
- Testing instructions.
- Benchmark results.
- Known limitations.
- Roadmap.

### docs/architecture.md

Document:

- Component boundaries.
- Data flow.
- Database design.
- Repository ingestion.
- Static analysis.
- Retrieval.
- Assessment generation.
- Evaluation.
- Mastery scheduling.
- Security boundaries.
- Architectural trade-offs.

Include Mermaid diagrams where useful.

### docs/evaluation.md

Actual evaluation methodology, results and limitations.

### docs/engineering-decisions.md

Document important decisions and alternatives considered.

### docs/security.md

Threat model, repository handling, AI provider privacy and execution restrictions.

### docs/portfolio-case-study.md

Prepare a concise technical case study describing:

- The real-world problem.
- System design.
- Engineering challenges.
- Why static analysis and AI are combined.
- Retrieval architecture.
- Evaluation strategy.
- Measured results.
- Limitations.
- Future improvements.

Do not exaggerate capabilities or invent metrics.

The documentation must enable another engineer to reproduce and understand the system.

---

## 30. Dogfood Understood

Once the core application is working, use Understood to analyze its own repository.

Verify that it can:

- Ingest itself.
- Identify its own modules.
- Produce its own architecture graph.
- Navigate to real source files.
- Explain its ingestion pipeline.
- Identify its retrieval components.
- Extract technical concepts used in its implementation.
- Generate relevant engineering questions about itself.

Include this as a demonstration case when successfully verified.

This is more valuable than a generic demo using fabricated repository data.

---

## 31. Quality standards

Throughout implementation:

- Prefer simple, explicit solutions.
- Maintain strong typing.
- Keep module responsibilities clear.
- Avoid premature abstraction.
- Avoid duplicated logic.
- Avoid unnecessary dependencies.
- Do not swallow errors silently.
- Do not leave placeholder functionality in completed modules.
- Do not introduce AI when deterministic code is more reliable.
- Ensure AI-generated results have provenance.
- Use meaningful variable and function names.
- Write comments for important reasoning, not obvious syntax.
- Preserve reproducibility.
- Maintain accessibility.
- Maintain a professional Git history.

Prioritize correctness over the number of features.

---

## 32. Definition of done

The minimum viable product is complete when a developer can:

1. Start Understood using documented instructions.
2. Import a supported public repository.
3. Observe real indexing progress.
4. Explore a source-derived architecture graph.
5. Inspect components and navigate to real code.
6. Ask repository-specific questions with valid source citations when a model provider is configured.
7. Discover technical concepts used in the repository.
8. Complete a personalized assessment.
9. Receive rubric-based feedback.
10. See assessment progress persisted.
11. Receive a review recommendation.
12. Repeat the workflow with another repository.

Additionally:

- Relevant tests pass.
- CI is configured.
- Documentation is accurate.
- Git commits are incremental and conventional.
- No commits contain AI co-author attribution.
- No secrets are committed.
- Known limitations are documented.
- The interface is visually inspected where tooling permits.

---

## 33. Final execution report

After completing implementation, report:

- Implemented features.
- Architecture and major technical decisions.
- Repository structure.
- Commands to run the application.
- Required environment configuration.
- Actual tests executed and results.
- Actual benchmark results.
- Security measures.
- Known limitations.
- Unfinished features.
- Number and summary of Git commits created.
- Current Git status.
- Recommended next development priorities.

Be explicit about anything that could not be tested or completed.

Do not falsely claim the application is production-ready.

---

## Final instruction

Begin implementation now.

Inspect the repository, establish the roadmap, and execute the prioritized phases autonomously.

Use specialized agents when genuinely beneficial.

Commit after every small, meaningful implementation checkpoint without adding co-author attribution.

Maintain professional engineering standards throughout.

Do not spend the entire development allowance planning. Build, test, inspect, improve and document.

Understood must become a real product that developers can use to understand the software they build and develop genuine engineering competence in the age of AI.

**Build it. Understand it. Own it.**