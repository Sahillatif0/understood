# V4 live integrated teaching evaluation

Evaluated production code at `53e576e`. The separate V4 authorization capped inference at four physical requests. Two were sent. The second ended in a provider error, so the runbook stopping rule withheld cases 3 and 4. No production prompts, retrieval, application code or benchmark inputs changed.

## Controls

The starting physical request count was zero for this evaluation. The pinned local entries were MyPortfolio `010aa3acbc35ac8e183b72e45b82fcfaea6d870e`, TuraVil `6e797542eb2601b477cf9cb0d9f52190512ccdd4` and Understood `c836bef32e66dd79543aafe3fcf36e15a6698da2` in a fresh isolated PostgreSQL schema. Production endpoints compiled the packs. The evaluation verified the transmitted ranges against both the index and the pinned Git source, reviewed the resulting bodies and allowed only exact SHA-256 matches at the adapter boundary. The transport counted physical inference before dispatch. The standard OAuth adapter checked the authenticated model catalog. No raw credentials were recorded. Captures used no network transport. Remote embeddings remained disabled even when generation was enabled.

Only the evaluated entry received temporary sharing consent per invocation. The cleanup restored its original off state after both the capture and live request. A final independent read confirmed all three entries off. There were no inference retries, provider switches or secondary model calls. The six frozen M9 requests remain reserved. The application produced a local, non-inference fallback in case 2.

## Case 1 · MyPortfolio feature discovery

`POST /intelligence/project?propose=true` returned a valid strict JSON artifact with the purpose “A personal software engineering portfolio that appears to showcase Sahil Latif’s work and provide résumé and contact links.” The deterministic inventory remained empty. The production UI labeled the four proposals “AI proposals · Review against source.”

| Proposed feature               | Generated workflow                                                                                                                                      | Source review                                                                                                                                                                                                                                                         |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Explore projects               | “Visitors can scan a list of project names, descriptions, and tools, then follow available project links or the GitHub projects link.”                  | Supported by `src/components/ProjectIndex.tsx:28–53`. The loop displays each record and the conditional renders an anchor only when the URL is present. The artifact correctly says the pack lacks the array declaration.                                             |
| Follow featured project links  | “The project-link component can present an Open FAST Timetable link alongside a source link, or a GitHub profile link when its live option is not set.” | The conditional is supported by `src/components/Story.tsx:105–114`. The pack omits call sites and URL definitions. Independent inspection of the pinned file confirmed a timetable call site with that option enabled. This overlaps the first proposal as a feature. |
| Navigate and access the résumé | “Visitors can use the main navigation, skip to the main content, return to the top, or follow the résumé link.”                                         | Supported by `src/components/Navbar.tsx:10–23` and its mount in `src/app/page.tsx:1–30`. The PDF's availability and the full navigation destination list were explicitly outside the pack.                                                                            |
| Contact the portfolio owner    | “Visitors can read the invitation for engineering roles and collaborations and use the displayed email link to initiate contact.”                       | Supported by `src/components/Epilogue.tsx:10–33`. The source shows a mail link. It supplies no email delivery or reply evidence, which the model explicitly acknowledged.                                                                                             |

The pack contained these five source excerpts and `next-env.d.ts:1–6`, an irrelevant generated declaration. All four workflow descriptions were supported at their stated scope. One overlaps another, so there were **four supported proposals and three distinct visitor goals** in this result. Coverage and precision outside this single project are unknown. The source reviews checked behavior independently of reference acceptance. The model gave practical learning topics for each feature, but phrases such as “data-driven,” “conditional rendering” and “semantic navigation” are topic labels rather than a beginner lesson. The result contains no invented account, backend, synchronization or external delivery capability.

MyPortfolio’s cached GET returned the same four proposals and reported zero generation requests. The browser rendered them directly from that persisted result with sharing off. The proposal contains a learning-subject suggestion and source links. Its UI has no action to turn the suggestion into a scoped contextual lesson, so the evaluation submitted the dependent question through the existing question endpoint.

## Case 2 · MyPortfolio guided teaching

Selected the supported **Explore projects** proposal. Asked: “I vibe-coded this website and do not understand the Explore projects feature. Teach me what a visitor sees, where the project information comes from, and why some projects get an open link while others do not. Start with an everyday example, then connect it to the actual implementation.”

The production pack supplied `ProjectIndex.tsx:28–53`, sufficient to explain project rows and the link rule. It missed the adjacent `PROJECTS` declaration at lines 1–26, so the pack could not establish where the array was defined or use its actual entries as fully sourced examples. Five less relevant ranges came from About, README, SPEC, the mascot and a separate story interaction.

The provider returned HTTP 200, then one SSE `error` event. The adapter classified it as provider rejection and recorded 225 received bytes. There was no completed generation, served model identity, machine error code, request ID or usage. The exact provider cause is unavailable. Application diagnostics recorded `provider_failed`. No model claims or teaching blocks were published. The actual displayed result was:

```text
No grounded answer was established. Candidate source excerpts:
[1] src/components/ProjectIndex.tsx:28–53
[2] src/components/About.tsx:1–26
[3] README.md:5–8
```

The UI labeled this “Source excerpt fallback” and showed the adapter's generic failure message. The first candidate opened the correct indexed source at line 28 by keyboard. The fallback neither made unsupported claims nor taught the feature. Analogy, progressive technical depth and structured teaching remain untested live.

## Cases 3 and 4 · Captured and reviewed only

| Case                         | Evidence sufficiency before inference                                                                                                                                                                                                                                                                                                                                                                      | Outcome                                                                                                  |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| TuraVil inquiry workflow     | `inquiry-form.tsx:1–14,21–65,66–81` establishes the user submission, server action import and feedback. `actions.ts:1–20,21–58` establishes validation, configuration early exit and the timed outbound request. Sufficient for a conditional walkthrough through the response. Inbox delivery remains outside the source. Three additional excerpts covered the studio, implementation notes and privacy. | Withheld under the provider-failure rule. No generated content, interface result or teaching assessment. |
| Understood repository import | `repositories/routes.py:178–186`, `ingestion/jobs.py:48–62,112–128,169–188` and `ingestion/worker.py:34–55,137–146` support handler acceptance, persisted work, worker claim, fetching and indexing preparation. The pack omits publication and the exact condition for browse readiness. The HTTP test excerpt shows acceptance, without proving worker execution.                                        | Withheld under the provider-failure rule. No generated content, interface result or teaching assessment. |

## Usage and browser evidence

All planned requests used ChatGPT Responses, configured for `gpt-6.1-terra`, low reasoning, `store:false` and `stream:true`. Case 1 used strict JSON schema and served the requested model. Case 2 used JSON-object mode. Cases 3 and 4 were captures only.

| Case | Physical requests | Serialized request bytes | Input / output tokens | Adapter / endpoint elapsed | Disposition                                          |
| ---- | ----------------: | -----------------------: | --------------------- | -------------------------- | ---------------------------------------------------- |
| 1    |                 1 |                   10,180 | 2,890 / 772           | 21.833 s / 22.165 s        | Completed, valid, cached                             |
| 2    |                 1 |                   11,497 | Unavailable           | 2.334 s / 2.598 s          | HTTP 200, terminal SSE error, local excerpt fallback |
| 3    |                 0 |          12,918 captured | —                     | —                          | Withheld                                             |
| 4    |                 0 |          12,039 captured | —                     | —                          | Withheld                                             |

The two physical requests transmitted 21,677 serialized bytes. The completed request reported 3,662 total tokens and zero reasoning tokens. Failed-request tokens, cached-input counts and monetary cost are unavailable.

Chromium showed the actual cached proposal response and the exact case 2 response replayed into the existing question form without another inference. It checked desktop 1440 × 900 and mobile 390 × 844 with reduced motion, absence of page overflow, keyboard source navigation and zero POSTs during local interactions. Because no valid live question artifact contained blocks, this run could not verify live step interaction, depth switching or motion for generated teaching. The recording shows the genuine fallback and proposal UI. It contains no fixture teaching blocks.

Local artifacts are in `test-results/v4/real-world/integrated-live/`. The four reviewed request captures, `raw-1.json`, `live-result-1.json`, `live-result-2.json`, `diagnostic-*.json` and `physical.jsonl` document the inputs and outcomes. `case-1-proposals.png`, `case-1-mobile.png`, `case-2-desktop.png`, `case-2-mobile.png` and `case-2-source.png` show actual output. A Chromium WebM is in `motion/`. These artifacts stay local with the source excerpts.

## Personal alpha verdict

Suitable for a supervised personal alpha of feature discovery and source inspection. Live integrated teaching has **insufficient verification** for personal alpha acceptance. This evaluation observed one useful discovery artifact, no live generated teaching blocks and one provider failure. The biggest actionable product gaps from this run are the missing adjacent data declaration in scoped retrieval and the lack of a direct scoped lesson action from a proposal. The mobile proposal prose also repeats “Try learning about” before a capitalized generated sentence, and long source labels wrap mid-name. The provider's underlying failure cause is still unknown. No broad generalization, human learning or public-release conclusion follows.
