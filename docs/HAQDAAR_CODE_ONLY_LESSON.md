# Haqdaar: teach the grant application from code alone

Pinned repository revision: `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f`. The exercise uses indexed implementation and an existing browser test, not the README. These are statements about the code, not a claim that a case ran or that a real benefit was paid.

## Example lesson

**Start an application.** From the citizen home screen, start a new application. It creates a draft for the selected program and opens the wizard. If the network fails, it queues draft creation and opens the offline wizard. See `frontend/src/citizen/Home.tsx:81–110`.

**Fill in the form and check your answers.** The wizard asks for consent, the applicant's and spouse's details, district and household information, income, a payout phone number, and two document photos (identity card and death certificate). The browser test shows the review-and-submit button, a reference code in the confirmation, and the same code under My Applications. A reference code means the application can be tracked, not that it was approved. See `frontend/src/citizen/ApplyWizard.tsx:47–62` and `frontend/src/e2e/golden_path.spec.ts:24–64`.

**What Submit actually does.** The client saves the review answers and posts the submit request. The server checks authorization and the case state, rejects missing program requirements or document photos that need a retake, marks a valid draft Submitted, and queues background processing. See `frontend/src/citizen/ApplyWizard.tsx:492–507` and `backend/app/api/v1/cases.py:681–766`.

**When a person reviews it.** The rules send flagged cases, certain failed or unknown checks, and low-confidence results to a human. An unavailable external service waits rather than guessing; some missing information prompts a follow-up first. The worker saves the outcome and the handoff note. See `backend/app/engine/router.py:336–403`, `backend/app/agent/case_agent.py:514–536`, and `backend/app/api/v1/officer.py:295–318`.

## Product decision

Keep the default overview as orientation, not as evidence of workflow coverage. Reuse the existing Investigation service and its revision-scoped repository tools. Do not silently switch its provider or enable external source sharing. Before trying ChatGPT, evaluate a bounded run against the seven anchors in the companion code-only smoke test. The current one-action-per-planning-call interface cannot cover this scripted search/read sequence within its five-model-request cap; test bounded batched reads offline first. Keep the independent expected anchors out of the model's context. Report retrieved evidence, unsupported claims, request count and lesson quality separately. Seeing the anchors with scripted reads is not proof of autonomous discovery or a beginner pass.
