# Understood personal alpha: offline pilot and release gates

The current build is suitable for a supervised offline UX pilot, not a release claim. Use a
saved lesson and a fixture practice exercise; do not present fixture content as live output.
Use disposable data with source sharing disabled. Don't ask anyone to upload private code.

## Run a five-minute Ask-first check

Give one person an indexed, public repo they have not seen, with source sharing disabled.
Keep the wording neutral: “A project row has a title but no address. Find out whether the
row is still clickable, and show me the exact code that tells you.” Use this scenario only
with a pinned fixture where the answer is known, or pick an equivalent behavior from the
repository being tested.

Start them from the default workspace without explaining the navigation. Note their first
click, time to the first relevant answer, whether they reach the right file and line without
help, and any wrong turns. Have them explain what changes if the address is present. If they
get stuck, write down where before helping. Do not record personal information. This quick
check is qualitative and does not replace the learner session or release gates below.

## Run a 15-minute learner session

Start with at least two people new to the code and two experienced developers. Treat the
first round as qualitative; report counts alongside observations. No recruitment or
recording without the owner's and participant's consent.

1. **Before the lesson.** Give the learner one new repository task. Ask what they think the
   feature does and what they would check first. Don't show the rubric, code path, or labels.
2. **Navigate.** Start at the project overview, find the feature, then read the first
   explanation. Record first click, time to first relevant explanation, and any wrong turns.
   Ask what they would do next without naming any UI controls.
3. **Predict and explain.** Run one practice case, read its feedback, then answer a fresh
   transfer case not shown in the lesson. Ask for a reason in their own words. If they change
   their mind, record what evidence caused the change rather than coaching them.
4. **Inspect.** Locate the relevant file, line, and revision. Switch from Simple to Technical
   and back. Verify their position and answer survive. Give experienced users a second task:
   follow a trace to its source and distinguish a resolved from an inferred relationship.
5. **Debrief.** Ask which screen felt crowded, which term was introduced too early, and what
   information they expected but couldn't find. Make a distinction between helpful and
   merely attractive content.

Use counterbalanced cases: half start with the feature link rule, half with the paused-run
rule. Example transfer cases: (1) a project row with a name and tools but no address,
(2) an unlocked run that is not paused. Don't repeat the exact interaction samples.
Assess a fresh case with potentially misleading runtime wording separately.

| Session | Cohort/device | First action and time | Wrong turns / cues | Explanation correct? | Transfer correct and why? | Source/revision found? | Crowding or confusion |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | |

Score explanation, prediction, and source independently as pass/fail/not attempted. A right
answer without the causal reason is not a transfer pass. Track feedback without names or
screenshots unless separately agreed. Do not substitute scripted browser actions for users.

## Run the booking transfer pilot

Use a fresh, disposable local workspace. Get the owner's approval before recruitment
and obtain consent at each visit. The facilitator runs the following from the checkout
and keeps this guide and the terminal out of the learner's view.

1. Run `python scripts/learner_pilot.py --start beginner` or use `--start experienced`.
   Read the first scenario aloud. Explain that time and party size are separate
   decisions in two revisions. Allow “I don't know”. Mark each decision correct only
   when the learner predicts both revisions unaided. Score the reason separately.
2. Let the participant open the booking demo, inspect its rules, index the sample update
   and compare the two revisions. Mark source success only if they locate both checks
   in `src/booking.ts` without help. Close the app before reading the second scenario.
3. Give the learner the random return code. At least 24 hours later run
   `python scripts/learner_pilot.py --return-code CODE` with the app closed.
   Avoid discussing the delayed scenario ahead of time.
4. Run `python scripts/learner_pilot.py --report`. Compare the counts and denominators
   for each cohort. A missing return is pending, not a failure. Each pass requires
   both predictions and a correct explanation. Baseline responses can be guesses.
   The pilot measures performance on these cases and cannot establish causality.

Facilitator key for the two immediate forms and the delayed case

| Minutes / size | Time before → after | Size before → after |
| --- | --- | --- |
| 45 / 6 | No → Yes | Yes → Yes |
| 50 / 7 | No → Yes | No → No |
| 30 / 2.5 | No → Yes | No → No |

Require an explanation of the inclusive cutoff changing from 60 to 30 minutes
and the unchanged integer requirement from 1 through 6. Keep codes private.
Only cohort, task order, timestamps and scores are stored in the ignored
`artifacts/learner-pilot/CODE.json`. Delete the corresponding record on withdrawal.
No recordings, learner answers or source snippets are stored by the scoring script.

## Gate decisions

| Gate | Minimum evidence for personal alpha |
| --- | --- |
| Grounding | No unsupported essential claims or invented citations in the scored sample. A wrong claim is a blocker, even when it sounds useful. Verify source windows and exact revisions. |
| Usability | At least three of the first four participants, including at least one in each cohort, complete their primary journey and fresh prediction without coaching. Any common blocker gets fixed and retested. |
| Generalization | Independent reviewers score six frozen tasks across task families and at least one previously unseen repository. Include an appropriate abstention and report correctness separately from style. |
| Recovery | Automated API/worker tests cover queued, running, failed, retried, and published states; a separate operator/browser pass checks the old snapshot stays usable until publication. |
| Reliability and privacy | Source sharing and image generation default off where required, no external calls during offline/replay runs, precise source permissions, no unexpected writes, and no critical open regression. |
| Live authoring | A newly scoped run yields a source-correct interactive exercise. Verify both outcomes, cached reopen, and the full UI. An adapter error is not a teaching-quality result. |

For public release, repeat with more learners and repository types, compare provider
reliability and cost under approved budgets, close remaining platform and accessibility
gaps, and obtain explicit deployment approval. Keep live features opt-in until their gates
pass. Preserve the existing Field Guide interface and access to engineering details.
