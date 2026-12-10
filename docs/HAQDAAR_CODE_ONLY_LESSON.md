# Haqdaar: teach the grant application from code alone

Pinned repository revision: `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f`. The exercise uses indexed implementation and an existing browser test, not the README. These are statements about the code, not a claim that a case ran or that a real benefit was paid.

## Example lesson

**Start an application.** From the citizen home screen, start a new application. It creates a draft for the selected program and opens the wizard. If the network fails, it queues draft creation and opens the offline wizard. See `frontend/src/citizen/Home.tsx:81–110`.

**Fill in the form and check your answers.** The wizard asks for consent, the applicant's and spouse's details, district and household information, income, a payout phone number, and two document photos (identity card and death certificate). The browser test shows the review-and-submit button, a reference code in the confirmation, and the same code under My Applications. A reference code means the application can be tracked, not that it was approved. See `frontend/src/citizen/ApplyWizard.tsx:47–62` and `frontend/src/e2e/golden_path.spec.ts:24–64`.

**What Submit actually does.** The client saves the review answers and posts the submit request. The server checks authorization and the case state, rejects missing program requirements or document photos that need a retake, marks a valid draft Submitted, and queues background processing. See `frontend/src/citizen/ApplyWizard.tsx:492–507` and `backend/app/api/v1/cases.py:681–766`.

**When a person reviews it.** The rules send flagged cases, certain failed or unknown checks, and low-confidence results to a human. An unavailable external service waits rather than guessing; some missing information prompts a follow-up first. The worker saves the outcome and the handoff note. See `backend/app/engine/router.py:336–403`, `backend/app/agent/case_agent.py:514–536`, and `backend/app/api/v1/officer.py:295–318`.

## Product decision

Keep the default overview as orientation, not as evidence of workflow coverage. Reuse the existing Investigation service and its revision-scoped repository tools. Do not silently switch its provider or enable external source sharing. Before trying ChatGPT, evaluate a bounded run against the seven anchors in the companion code-only smoke test. The current one-action-per-planning-call interface cannot cover this scripted search/read sequence within its five-model-request cap; test bounded batched reads offline first. Keep the independent expected anchors out of the model's context. Report retrieved evidence, unsupported claims, request count and lesson quality separately. Seeing the anchors with scripted reads is not proof of autonomous discovery or a beginner pass.

## Interactive visuals across repositories

The hand-authored Haqdaar review is now a test fixture rather than a special case
in the app. In **Explain from the beginning → Try a decision from the code**,
the same interface builds examples on demand from an indexed repository version.
There is no repository-name or commit allowlist, no provider call, and no
execution of the source. The screen cites the guard and the next line separately.

The supported subset is a direct Python guard with an explicit error and a
following statement in the same function. The UI shows where execution continues
but does not assume the entire workflow succeeded. If the parser cannot establish
the supported shape, it leaves the overview unchanged and says no supported
decision was found when the learner opens the panel. It does not draw a fake flow.
For now this is not a whole-project walkthrough or a cross-language generator.

Checked through the product UI using two real indexed repositories: Haqdaar
`f0a3069` (required photo marked for retake) and Understood `ae2c634` (repository
lookup present or missing). Both outcomes rendered, and the inspected source
returned the exact path and start line. This demonstrates reuse, not broad
language or workflow coverage.

### Beginner-first copy

The scenario now leads with the choices and consequence, not the Python
expression. A literal status comparison can become a label such as “Needs
retake”; a missing-value check becomes a choice about what is available. Unknown
conditions stay generic rather than guessing their meaning. The exact condition
is under **Show the code condition**, and each outcome still jumps to its own
source line. This is deterministic and does not use a model.

### Connected decision paths

The decision player can now follow consecutive checks inside a single Python
function. It can continue to a source-backed return or status assignment. A
failed check offers no forward control. Unsupported control flow breaks the
sequence rather than being glossed over. Local setup statements are not executed;
the choices simulate what the checks see. This is deliberately not a full
browser-to-worker simulation.

On the pinned Haqdaar source the submit handler connects three checks (required
details, required documents, and retakes) before setting Submitted. A different
repository exercises a missing-or-found lookup and shows the return directly.

### Screen to tracking preview

A bounded source join can link a JSX control, its statically shaped client
request, and a unique Python route with a literal router prefix. It only shows
declared roles from explicit dependencies, not inferred permissions. If the
request result feeds a visible reference and a matching browser assertion checks
the same value after navigation, the player offers an illustrated tracking step.
It does not run the app, claim that the source test passed, or simulate an
approval. A draft save invoked by the same button cannot inherit the subsequent
submit request's tracking evidence.

This starts at Haqdaar's review screen, not the first page of application
creation. Other routers, dynamic expressions, origin resolution, roles with
complex policies, and CLI visual coverage are not established by this pilot. The
role-labeled feature picker is intentionally partial. See
`benchmarks/teaching_holdout/ONBOARDING_COMPARISON.md` for the learner study.

### Guided demo and visual forms

The confirmation test now contributes preparation evidence before review when the
same test explicitly opens a route and identifies the matching submit control.
The guide previews the tested stages without collecting real applicant data.
The broader role explorer lists labeled declarations even for operations without
a playable walkthrough. The terminal view reads literal argparse declarations;
the input/output view illustrates a source-backed string operation on samples.
Neither runs arbitrary repository code.

The first-run briefing uses the user's reference as visual direction: big
type, moving the engineering context to the left, and a layered source diagram
on the right. The diagram uses documented step labels when available and is
otherwise labeled as an exploration guide. It is not a runtime trace.
