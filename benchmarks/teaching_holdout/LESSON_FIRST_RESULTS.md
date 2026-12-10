# Lesson-first rollout: offline results

This is a local verification report, not a live model or learner study. No
provider calls, real applications, or real photos were involved.

| Check | Outcome |
| --- | --- |
| Haqdaar at `f0a3069e8f693fd45aa0a51928eb9f19ec20ad4f` | Chromium at 390 and 1280 px: the lesson opens from Today, starts with the test-backed form stages, blocks a flagged photo, allows a replacement to continue, shows Submitted, and reveals the same synthetic reference in My Applications. The source drawer returned the exact check in `cases.py`. |
| Screen role map | Haqdaar returned 16 static screen declarations; Chromium found the Auditor group and Scam Check in the no-explicit-role group. The UI does not infer public access from that group. |
| Understood at `ae2c634af68e3c493a8239276a7175d64fc7b55a` | The repository-lookup decision and its resulting value worked without Haqdaar-specific UI or content. |
| PyPA Installer at `d8b9c446604811a3e3e3b2eec6d0223f51cd867a`, README withheld | One terminal preview. Chromium displayed `--destdir` and opened `src/installer/__main__.py`. The preview does not run package installs. |
| PyPA Build at `acd4701f6321b91023ed912f3719124413e0c376`, README withheld | No walkthrough. The parser can read its argument declarations directly, but the current source discovery excludes directories named `build`, including this project's actual `src/build` package. The preview does not claim support. |
| p-limit at `a8a6fbec4e0e866d6d779b10889bb4f5567e70eb`, README withheld | No walkthrough. This JavaScript concurrency library does not match the supported examples. The UI gave the explicit empty state instead of inventing a walkthrough. |
| API | Ruff check and format passed; 279 tests passed and 22 skipped in the local run. The CI Postgres migration job was not reproduced. |
| Web | Biome, TypeScript and production build passed from a clean tracked export. Hosted CI has not rerun for these commits. |

The browser run used the existing app frontend and API with isolated indexed
snapshots and outbound networking disabled for the API. The README-free
snapshots omit those files for the run without changing the upstream commits.
These are smoke checks, not a representative success rate. Neither failures nor
measurements with known projects should be counted as learner outcomes.

## Review before publication

Compare the cloud commits against any unpublished desktop work. The patch
is based on `ae2c634`; do not apply it blindly over a diverged worktree.
No permanent deployment, merge, or outbound publishing action is part of this
offline result. Once reconciled, rerun GitHub Actions (especially PostgreSQL and
Alembic) and verify the deployment from its actual URL.

## First scored newcomer sessions

Use [the matched protocol](ONBOARDING_COMPARISON.md). Before sessions, choose
two new repositories with evidence that can be independently graded. Do not
reuse any repo in the smoke table. Have the grader freeze the answers and code
references before either tool sees the questions.

For the smallest counterbalanced pilot, use two newcomers of roughly similar
experience. One starts with Understood on repo A, then uses ChatGPT on repo B;
the other starts with ChatGPT on A, then uses Understood on B. Eight minutes per
session. Keep the repository revision, visibility and prompt identical within
each repository; a learner never sees the same repo twice.

Record one row per session in [the results sheet](NEWCOMER_SESSIONS.csv).
Score purpose/user, changed-input prediction, and source location each as
pass or fail. Report individual outcomes, completion, and active time. With
two people this is a usability signal only, not statistical evidence of
superiority. No sessions or live provider requests have been run.
