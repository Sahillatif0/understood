# Codex Cloud handoff — Field Guide reference redesign

## Goal

Continue the production Understood web-app redesign on `codex/field-guide-reference-redesign`. Match the five supplied screens in `design/new-design/` as closely as possible while preserving real indexed data, source citations, keyboard use, mobile behavior, and the existing backend. This is the actual Next.js app, not a demo. Do not change `main`, deploy, add providers, or make inference requests.

The branch was created from `df28b98` (`origin/dot/shared-capability-map`), not from `main`; it includes the existing Dot product work. Check ancestry and dependencies before proposing a PR to `main`.

## Current implementation

- The existing workspace now has a cream/forest Field Guide shell and the Feature Atlas selects real indexed entries and previews them in place.
- Haqdaar has a source-backed document-photo journey, synthetic prediction, and before/after comparison. No real photo is uploaded or application submitted.
- Humanize has a bounded byte-size prediction tied to indexed conversion evidence. It is an illustration, not execution of repository code.
- Flask has a static request walkthrough built from indexed function/source facts. Its source pane highlights the selected line; this is not runtime tracing.
- The source-sharing settings remain off. UI interactions make no inference requests.
- Five reference images are included in `design/new-design/` so Cloud can inspect the actual visual targets.

## Highest-priority remaining work

Inspect the references and current browser output side by side before editing. Current screens are functional, but are still visibly less faithful than the target: Journey Map artwork is simpler and less lush; lesson pages retain more workspace chrome and supporting source content than the references; Technical layout and illustration composition need refinement. The visual system should remain light, cream, forest green, sage and ochre. Do not claim completion based on tests alone.

Keep the story source-backed. Do not invent role permissions, runtime outcomes, external-delivery success, or user/application data. Preserve clearly labeled learning simulations and uncertainty.

## Local run and browser review

Start PostgreSQL and the API using the repository's normal setup. Keep source sharing disabled:

```powershell
cd apps/api
$env:UNDERSTOOD_ALLOW_SOURCE_SHARING='false'
$env:UNDERSTOOD_ALLOW_CHATGPT_SOURCE_SHARING='false'
uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8001
```

In a second terminal:

```powershell
cd apps/web
$env:PORT='3005'
$env:UNDERSTOOD_API_ORIGIN='http://127.0.0.1:8001'
npm run dev
```

The deterministic browser smoke requires the listed public repositories to already be indexed in the local database:

```powershell
cd apps/web
python tests/reference_design_smoke.py
```

It captures five views at 1586×992, 1280×800 and 390×844 in `test-results/design-redesign/`, tests keyboard and source interactions, and checks that no inference endpoints are called. That directory is ignored by Git. Review the PNGs themselves and create fresh side-by-side comparisons against all five references after any layout changes.

Focused checks:

```powershell
cd apps/web
npm run lint -- --diagnostic-level=error
npm run typecheck
node --experimental-strip-types --test tests/byte-prediction.test.mjs tests/field-guide-evidence.test.mjs tests/project-sweep.test.mjs
```

## Review notes

The production build, typecheck, lint at error level and 14 focused frontend tests passed locally. The source check now requires both the indexed Editor.js heading and its class declaration at line 33. Flask tests verify the form read, depth changes, full source jump and database insert. A mobile failure showed the inline inspector collapsed after switching depth. It now stays mounted during depth changes.

The five reference PNGs are tracked. The indexed database is local. Cloud needs its own database and worker with the revisions in apps/web/tests/REFERENCE_DESIGN_REVIEW.md. The repository picker accepts the GitHub URLs for those repositories. Inspect the latest captured views at the reference width alongside the PNGs. Compare the actual desktop and mobile layouts separately.

Remaining differences include the repository slug and observed menu labels in the Atlas, simpler vector landscaping in the Journey Map, a linear ruler with the answer withheld, synthetic specimens and explicit keyboard controls in Compare Outcomes, and a source-order outline with actual conditional branches in Technical. Preserve the distinction between a static code reading and runtime observations. Leave main and deployment untouched.

Chromium passed the five flows at 1586, 1280 and 390 pixels after the source fix. The last spacing adjustment targets labels and synthetic photos on small displays.
