# Learn plan completion audit

The Learn redesign is complete only when each planned capability has been
checked against the current implementation and its behavior. Passing an
individual test suite does not establish that the whole plan is complete.

## Requirements to verify

- Project, concepts, and changes learning modes, including a project-specific
  path that contains only topics supported by the indexed repository.
- Lessons covering the concept, its purpose, contrasting approaches, project
  evidence, execution, consequences, misconceptions, alternatives, practice,
  knowledge checks, and suggested next topics. General teaching must be
  distinguished from claims supported by the project source.
- Simple, detailed, and technical depth across lessons, with progress and
  position retained when depth changes.
- Teaching-quality example ranking and appropriate simple, project, and
  advanced examples where the indexed source supports them.
- Learn home, lesson navigation, source access, and responsive layouts.
- Topic-specific interactive visual explanations and code walkthroughs.
- Predict, trace, mistake finding, fill-in, comparison, explanation, and
  what-if exercises, with feedback grounded in the evidence provided.
- Contextual Ask from concept, project, architecture, and change views,
  carrying the relevant topic, source, and depth when available.
- Distinct progress states, evaluated practice, mastery evidence, review
  scheduling, and recommendations. Opening a lesson alone is not mastery.
- On-demand generated lessons, source validation, offline lessons, caching,
  reuse for unchanged source, and regeneration when relevant source changes.
- Accessibility, mobile and desktop behavior, performance, and end-to-end
  verification against representative indexed repositories.

## Known unfinished or unverified work

- A source-pattern execution exercise was disabled after review found that it
  could misread comments or unrelated code. It needs evidence-based handling
  and regression coverage before it can be enabled safely. Its selection no
  longer falls back to a different excerpt when the focused line is absent,
  and the lookup guard feedback no longer promises a later response. Exercise
  citations now identify matched lines. An independent review found remaining
  false positives from nested Python functions, mutually exclusive branches,
  different receivers, nested JavaScript callbacks, template literals, JSX,
  f-strings, and multiple functions in the same excerpt. A parser-based path
  is needed before the exercise can be enabled; the regex path remains off.
  A separate Python AST-based practice now supports selected comprehension,
  sum, membership-return (`in`/`not in` against literal tuple/list/set),
  ternary-return (`a if cond else b` / `not cond` with literal branches), and
  length-return (`len(name)` with shadowing and star-import guards) patterns in
  both backend and frontend. Phone (390px) and desktop (1280px) browser checks
  cover `comprehension_filter`, `sum_return`, `membership_return`, and
  `ternary_return` (`apps/web/tests/execution_fact_browser.py`). Browser checks
  for `len_return` and broader languages/patterns remain outstanding. The UI
  declines floating point sum starts and integers outside its exact arithmetic
  range until it can grade them accurately.
- Project purpose and selected architecture components now offer contextual
  Ask entry points. They carry the current depth and a source preference when
  relevant evidence is available. Phone and desktop browser checks cover the
  prepared question and preferred source for both entry points. Change
  cards can prepare questions about either available revision, with the chosen
  depth and source preference. Unit checks cover side and revision matching; a
  phone and desktop browser check confirms that before-source questions open on
  the earlier snapshot and preserve an existing draft until explicitly replaced.
- The lesson evidence visual allows learners to inspect source excerpts and
  distinguishes them from an execution sequence. All topic categories now offer
  at least three clearly labeled general comparison options (including what-if,
  fallback, wrong-type, and edge-case lenses) without claiming project runtime
  execution. Further topic-specific visual explanations and interaction remain
  to be assessed against the plan.
- Offline lessons now provide different general explanations at each depth for
  all 18 indexed concepts, with general misconceptions and trade-offs. Offline
  reflection prompts, hints, and grading criteria now also vary across
  `simple`, `detailed`, and `technical` depths (`_offline_reflection` in
  `apps/api/app/learning/contextual.py`, tested in
  `apps/api/tests/test_offline_guidance.py`). Offline `example` strings remain
  shared across depths until depth-specific examples are authored.
- Requirement-by-requirement verification summary:
  - Learning modes & project path: verified via curriculum/path tests and
    evidence-tier metadata (`5d2a498`).
  - Lesson sections & general vs project separation: verified in
    `contextual-lesson.test.mjs`, `execution_fact_browser.py`, and
    `lesson-evidence-visual.test.mjs`.
  - Depth switching & reading position retention: verified in
    `contextual-lesson.test.mjs` (`4ba1fbf`).
  - Interactive evidence visual: verified with 3+ comparison options per topic
    category (`lesson-evidence-visual.test.mjs`).
  - AST execution practice: Python `comprehension_filter`, `sum_return`,
    `membership_return`, `ternary_return`, and `len_return` verified by unit
    tests; first 4 verified on phone & desktop in Playwright. Other languages
    and `len_return` browser check remain open.
  - Contextual Ask & change questions: verified by phone/desktop browser checks
    noted above.
  - Progress & reflection hint tracking: verified with PostgreSQL snapshot
    isolation test (`ddf49c8`) and phone/desktop hint persistence test
    (`0b31062`).
  - Offline lessons & caching: verified via `test_contextual_lessons.py` and
    `test_offline_guidance.py`.
- Existing snapshots may need to be refreshed or reindexed to use improved
  example selection.

Update this document with concrete implementation and verification evidence as
each requirement is assessed. Do not mark a requirement complete solely
because a component or test with a similar name exists.
