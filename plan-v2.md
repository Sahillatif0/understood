# Understood V2 — Product Experience Overhaul

## Mission

Redesign the existing Understood application into a practical, intuitive engineering companion that helps developers understand the software they build, particularly when using AI coding agents.

**Understood — You built it. Now understand it.**

The current application is too technical, complicated and ineffective. File dependency graphs, semantic search and standalone quizzes do not provide a compelling reason for developers to use it.

We are changing the product experience, not rebuilding the entire technical infrastructure.

The application must proactively help developers understand their projects, features, architectural decisions and recent code changes.

## Execution and usage efficiency

- Work directly using the existing codebase.
- Inspect only files relevant to the requested changes.
- Reuse existing APIs, database models, parsers, embeddings, retrieval and components wherever practical.
- Do not rebuild working infrastructure.
- Do not spawn subagents or parallel agents unless absolutely necessary.
- Do not conduct exhaustive repository audits.
- Do not produce lengthy planning documents.
- Do not introduce unnecessary libraries or abstractions.
- Do not repeatedly read unchanged files.
- Run focused tests for modified functionality and a final integration check.
- Keep explanations and progress reports concise.
- Prioritize complete user experiences over additional technical features.
- Make small, meaningful conventional Git commits throughout implementation.
- Never include Co-authored-by or AI attribution trailers.
- Preserve existing user changes.

Briefly inspect the existing implementation, establish a compact task sequence and begin implementation immediately.

The requirements below supersede conflicting product and UX requirements in the previous plan.md.

## 1. Product philosophy

Understood is not a code visualizer, generic RAG chatbot, quiz platform or educational dashboard.

It is a personal engineering companion that answers:

- What have I built?
- How does my application actually work?
- How does a particular feature work internally?
- What did my AI coding agent just implement?
- Why were particular technologies or patterns used?
- What should I understand to maintain this software independently?
- What engineering knowledge am I gaining through my projects?

The user should not need to know which questions to ask to receive meaningful value.

Make understanding proactive, structured, contextual and effortless.

Organize the product around application functionality, not individual source files.

## 2. Simplified navigation

Replace the complicated navigation with four primary experiences:

- Today
- Understand
- Changes
- Knowledge

Keep repository selection, settings and provider configuration accessible without cluttering the main navigation.

Move existing raw dependency graphs, file explorers and technical search functionality into contextual advanced views.

Preserve useful existing functionality, but do not make users navigate technical tools to understand their projects.

## 3. Today — Personalized engineering briefing

Make Today the default application screen.

When no project exists, show a simple repository import experience that explains what the user will receive.

When a project exists, immediately present meaningful information:

- A concise explanation of the project.
- Recent development changes.
- Features recently added or modified.
- Important things worth understanding.
- Relevant engineering concepts.
- Recommended short walkthroughs.
- Previously encountered concepts worth revisiting.

The page should answer: “What should I understand about my project today?”

Example:

You recently implemented authentication in your Notes App.

Your application now supports JWT-based login and protected API endpoints.

Three things worth understanding:

- How JWT establishes user identity.
- How Express middleware protects routes.
- What happens when a token expires.

Estimated reading time: 5 minutes.

Every recommendation should lead to a useful explanation or walkthrough.

Use actual repository evidence. Never fabricate development activity, features or statistics.

If Git history or changes are unavailable, provide a project understanding briefing instead.

## 4. Understand — Human-readable project intelligence

This is the primary project exploration experience.

After repository ingestion, automatically generate a structured project understanding document.

Include:

### Project overview

Explain in clear language:

- What the application does.
- Who it is intended for, when inferable.
- Its main functionality.
- Technologies used and their actual responsibilities.
- How its major components communicate.
- Important architectural decisions and observable trade-offs.

Avoid generic framework descriptions.

Explain the specific implementation.

### System architecture

Replace the default file dependency graph with a simplified, meaningful system-level architecture.

Show functional components such as frontend, API, authentication, business logic, storage and external integrations only when supported by source evidence.

Explain connections and responsibilities.

Group files into logical systems instead of displaying every file as a node.

Allow users to inspect underlying files and dependencies through progressive disclosure.

### Feature discovery

Automatically identify meaningful application features from repository evidence.

For example, a Notes App might contain:

- User authentication.
- Note creation and editing.
- Note deletion.
- Database persistence.
- Input validation.
- Error handling.

Present features in understandable language with concise descriptions.

Do not simply convert directory names into feature names.

Use existing static analysis and retrieval combined with structured LLM generation where configured.

Every discovered feature must have supporting source references.

Distinguish confirmed implementations from uncertain inferences.

### Important engineering decisions

Explain significant decisions evident in the implementation:

- Why middleware is used.
- Why business logic is separated from routes.
- How the application handles authentication.
- Why a particular data storage approach is used.
- How errors propagate through the system.

If the original developer's reasoning is unknown, explain plausible benefits and trade-offs without claiming to know their intentions.

## 5. Guided feature walkthroughs

This is the most important functionality in Understand.

When the user selects a feature, generate a structured, step-by-step walkthrough of how that feature works in the actual repository.

Example: User Authentication.

Step 1: User submits credentials.

Step 2: Frontend sends an HTTP request.

Step 3: Backend route receives the request.

Step 4: Authentication service queries the database.

Step 5: Password verification occurs.

Step 6: Authentication token is issued.

Step 7: Frontend updates authentication state.

These are illustrative steps, not a hardcoded template. Discover the actual execution path from repository evidence.

For every step include:

- What happens.
- Where it happens.
- Why this step matters.
- Relevant source file and line references.
- A focused source code excerpt.
- The underlying engineering concept.
- Important edge cases or trade-offs where relevant.

Provide Previous and Next navigation.

Allow users to select steps directly.

Use a simple vertical execution flow or compact visual diagram.

Present the explanation prominently, with source code available alongside or through expandable sections.

Do not overwhelm users with complete source files or excessively long explanations.

Support two explanation depths:

- Simple: understandable overview.
- Technical: implementation details and engineering reasoning.

Clearly label static or inferred execution flows. Do not claim runtime tracing when it is not available.

At the end, provide a concise summary of what the developer should now understand.

## 6. Changes — Understand what you just built

Make this a core recurring-use feature.

Use Git history and available repository diffs to analyze changes between revisions.

Where local repository access permits, support recent working-tree changes as well.

For remote repositories, use available commit comparisons.

Allow users to select a recent commit or compare revisions.

Generate a development briefing containing:

- What changed in plain language.
- Features added, removed or modified.
- Important behavioral changes.
- Relevant architectural implications.
- New dependencies or engineering patterns.
- Technical concepts introduced.
- Potential edge cases worth investigating.
- Relevant files and source references.
- Recommended short walkthroughs.

Group related file changes into meaningful functional changes.

Do not simply summarize individual diffs or commit messages.

Example:

“Your application now uses JWT authentication instead of storing authentication state exclusively in the browser. Protected endpoints validate the token through newly introduced middleware.”

Then explain:

- How the new implementation works.
- Why the change matters.
- What the developer should understand.
- What might require further investigation.

Never assume changes were AI-generated. Describe changes regardless of authorship.

Potential risks must be labeled as potential concerns unless verified.

Cache generated briefings by repository and revision range. Do not repeatedly analyze unchanged commits.

Provide refresh and re-index actions where necessary.

## 7. Knowledge — Learning without feeling like school

Repurpose the existing concept extraction, assessment and mastery infrastructure.

Knowledge should represent engineering concepts the developer encounters through actual projects.

For each concept show:

- What it means.
- Why it matters.
- Where it appears in the user's projects.
- How the actual implementation uses it.
- Related concepts.
- Previous learning activity.
- Suggested review when relevant.

Avoid generic courses, artificial skill scores, excessive gamification and intimidating knowledge graphs.

Use understandable states such as:

- Encountered.
- Explored.
- Practiced.
- Demonstrated.
- Review suggested.

Do not equate reading an explanation with demonstrated understanding.

Do not infer competence merely from code present in a repository.

### Contextual learning

Replace mandatory standalone quizzes with small optional learning interactions embedded inside walkthroughs and change briefings.

Example:

“Your application validates JWTs before allowing access to protected routes. What would happen if someone obtained another user's valid token?”

Allow the user to:

- Think about the question.
- Answer in their own words.
- Reveal the explanation.
- Request a hint.
- Skip and continue.

Reuse the existing assessment engine when appropriate.

Provide constructive, source-grounded feedback.

Keep interactions short and relevant.

### Retention

Reuse existing scheduling or mastery mechanisms where practical.

Recommend previously encountered concepts when a review is useful.

Connect reviews to the user's projects and recent development activity.

Do not require users to follow a formal learning curriculum.

## 8. Repository-aware questions

Retain existing RAG and semantic retrieval capabilities.

Integrate them contextually rather than making search a primary navigation destination.

Allow users to ask questions while exploring a project, feature or change.

Provide suggested questions based on the current context.

Examples:

- Why does this middleware exist?
- What happens when this request fails?
- Where is this data validated?
- What would break if I removed this component?
- Explain this implementation more simply.

Ground answers in actual source evidence with navigable citations.

Use existing retrieval infrastructure instead of implementing another RAG system.

## 9. AI generation and efficiency

Reuse the existing configured AI provider and structured output mechanisms.

Introduce only the generation capabilities necessary for:

- Project understanding.
- Feature discovery.
- Guided walkthroughs.
- Change intelligence.
- Contextual explanations and learning.

Use compact structured schemas.

Analyze relevant code evidence rather than sending entire repositories to the model.

Generate the project overview and feature inventory once per relevant repository revision.

Generate detailed walkthroughs on demand and persist them.

Cache generated results using appropriate repository, revision, feature and schema identifiers.

Reuse existing generated explanations when possible.

Avoid excessive model calls for individual files, graph nodes or concepts.

Do not introduce multi-agent runtime pipelines.

If the provider is unavailable, retain useful deterministic functionality and clearly communicate which explanations require configuration.

Never fabricate AI-generated results.

## 10. UI and user experience

Redesign the existing interface into a calm, intuitive, professional developer product.

The interface should feel like a combination of a well-designed interactive technical document and an engineering workspace.

Prioritize:

- Clear typography.
- Readable explanations.
- Generous but efficient spacing.
- Meaningful visual hierarchy.
- Simple navigation.
- Progressive disclosure.
- Subtle borders and neutral surfaces.
- Restrained accent colors.
- Consistent iconography.
- Accessible interactions.
- Useful loading, empty and error states.

Preserve the existing visual system where it works.

Avoid:

- Generic AI dashboards.
- Excessive cards and bento grids.
- Large collections of metrics.
- Unnecessary badges.
- Huge file graphs.
- Excessive gradients and glowing elements.
- Decorative animations.
- Complicated filters as the primary experience.
- School-like quiz interfaces.
- Technical jargon without explanation.

Explanations should be the main content, not secondary panels attached to file graphs.

Use visual diagrams only when they genuinely improve understanding.

Ensure every primary interaction works.

## 11. Main user journey

The complete experience should be:

1. User imports or selects a repository.
2. Understood automatically explains the application.
3. User sees understandable features and system components.
4. User selects a feature.
5. Understood guides them through its actual implementation.
6. User explores relevant code and concepts naturally.
7. User optionally completes a short reflection.
8. User continues developing with their preferred AI coding tool.
9. User returns to Understood after making changes.
10. Understood explains what changed and what is worth understanding.

Make this journey obvious without requiring a user guide.

## 12. Reuse existing implementation

Preserve and adapt where possible:

- Repository ingestion.
- Static analysis and AST parsing.
- Dependency extraction.
- Embeddings and retrieval.
- Existing AI provider configuration.
- Database infrastructure.
- Source navigation.
- Concept extraction.
- Assessment generation and evaluation.
- Review scheduling.

Move raw file graphs and technical search into advanced or contextual views.

Do not perform a destructive rewrite.

Only modify backend contracts and persistence where necessary for the new user experiences.

## 13. Implementation priorities

Implement in this order:

P0:
- Simplified navigation.
- Automatic project overview.
- Functional feature discovery.
- Human-readable system architecture.
- Source-grounded guided feature walkthroughs.

P1:
- Git change intelligence.
- Development briefings.
- Today experience connected to actual project activity.

P2:
- Contextual learning interactions.
- Knowledge experience and relevant concept reviews.
- Contextual repository questions.
- Final visual refinement.

Complete a working P0 experience before expanding further.

Do not spend usage polishing secondary screens while the main understanding workflow remains incomplete.

If a feature already works, adapt it rather than rebuilding it.

## 14. Verification

Test the redesigned application using an existing indexed repository or a small controlled repository.

Verify:

- The application explains what the project does.
- Detected features represent real functionality.
- Walkthroughs contain valid source references.
- The architecture describes logical systems rather than merely files.
- Git briefings explain meaningful changes.
- Learning interactions relate to actual project implementation.
- Navigation and primary actions work.
- Existing provider configuration remains functional.

Perform focused frontend and backend checks.

Inspect the main user journey in the browser if available.

Fix obvious regressions and critical usability problems.

Do not run exhaustive benchmark suites or unrelated repository-wide audits.

## 15. Definition of done

Understood V2 succeeds when a developer can import a project and quickly understand:

- What the software does.
- How its major components work together.
- How individual features are implemented.
- What changed during recent development.
- Which technical concepts are worth understanding.

The developer should receive meaningful value without manually navigating source files, constructing search queries or completing mandatory quizzes.

Keep the existing engineering infrastructure behind the scenes.

Make the application useful first and technically impressive second.

Commit each meaningful implementation checkpoint independently, using conventional commits without co-author attribution.

At completion, provide only a concise summary of implemented changes, verification results, remaining limitations and how to run the application.

Begin implementation immediately.