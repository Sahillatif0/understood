# V4 Batch C independent review

Run with the [Batch A prerequisites](V4_BATCH_A_REVIEW.md). The fixture commits and indexes Field Notes, Dispatch Desk, and Workshop Ledger in an isolated PostgreSQL schema. It disables source sharing and leaves the regular workspace untouched. None of the indexed applications is executed.

```powershell
docker compose up -d --wait db
$env:PYTHONPATH = (Resolve-Path apps/api).Path
& apps/api/.venv/Scripts/python.exe apps/web/tests/v4_fixture_server.py --port 18008 --output test-results/v4/batch-c
```

In a separate PowerShell window at the repository root.

```powershell
Set-Location apps/web
$env:UNDERSTOOD_API_ORIGIN = 'http://127.0.0.1:18008'
node node_modules/next/dist/bin/next build --webpack
pnpm run start --port 13021
```

From the repository root, run the offline browser checks.

```powershell
python apps/web/tests/v4_teaching_smoke.py --all-pages --adaptive --project-teaching --web http://127.0.0.1:13021 --output test-results/v4/batch-c/browser
```

## Independent product checks

1. Use a clean browser profile. Open Field Notes, predict the outcome of the earlier and selected rules for one sample, and check both citations. Save an incorrect attempt on the selected revision and finish the lesson. Today should recommend the indexed concept using that attempt. Opening a lesson alone should not record mastery. Check that Knowledge retains the attempt and its source.
2. Open Dispatch Desk. Start **Learn this project** without a change comparison. Follow **At /dispatch** to the handler and the normalization implementation. Enter a mixed-case label with leading, trailing, and interior spaces. Explain the intermediate values. Change depth and confirm the same stop and source remain selected.
3. Inspect the remote status feature at 1440, 390 and 320 CSS pixels. Confirm the configured remote URL and its response remain unknown. Review the trace and actual source without opening a teaching example. Toggle reduced motion and check keyboard navigation. In the teacher, open **Other ways to learn** and confirm a generic example is labeled separately.
4. Open Workshop Ledger without a comparison. Follow the exported material-counting feature to the indexed Python file. Check what the function actually passes to `sum` and which input and runtime assumptions are unstated.
5. Review earlier/current citations and the invalidation and refresh tests. For indexing lifecycle verification on a supported host, follow [Field Guide release review](FIELD_GUIDE_REVIEW.md). The browser teaching fixtures use published revisions and do not by themselves verify live indexing transitions.

## Supervised human study

Recruit one consenting participant from each group. Use a separate clean browser profile for each and allow them to stop at any time. Ask participants to think aloud. Record only agreed notes and timing. Use the same task order for an initial feasibility run and counterbalance source-first versus guided-first assignments in a larger comparison. Keep the moderator silent until a participant asks for help. Record each hint.

| Participant              | Baseline before opening guidance                                                         | Guided task                                                                       | Transfer and technical investigation                                                                                                         |
| ------------------------ | ---------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Non-technical builder    | Describe what an archived note is and predict what the two indexed rules show            | Use the named slips and explain the rule reversal without reading the code aloud  | Predict both outcomes for a newly named archived note; locate the exact earlier revision if asked                                            |
| Computer science student | Describe what string cleanup might do to `"  A  B  "`                                    | Follow Dispatch Desk from its route to the two-operation experiment               | Explain why the interior spaces remain for `"  DaY  Two "`; find the call and the implementation files                                       |
| Experienced developer    | State what would be needed to verify a remote response and identify a likely entry point | Use the project and feature views to establish where the remote status comes from | Explain what happens when configuration is missing, which behavior cannot be established, and open the handler and its cited source directly |

Ask the same behavioral questions before and after guidance. Score each expected fact as correct, omitted, or contradicted. For transfer, require a prediction **and** its causal explanation in the participant's words. Agreement with a multiple-choice option alone does not count. Grade source accuracy separately. Record time and deliberate actions to the first correct explanation, time and actions to technical tools, backtracks, hints, and optional clarity feedback. Keep raw outcomes per participant and avoid generalizations from three sessions.

Human outcomes and independent acceptance are pending. The three fixtures establish a bounded offline check. Real-model teacher usefulness, the Milestone 8 indexing lifecycle and reduced-motion acceptance checks, and Milestone 9 release gates remain open. Any new live evaluation requires a separate authorized budget for fresh, independently reviewed cases. Preserve the six requests reserved for the original frozen pilot.

## Observed scope

- The static route fix covers explicit named handlers declared in the same module. Dynamic registrations and unsupported handler forms stay unresolved. The independent report's exact character-by-character wrapping was not reproduced, but the earlier dense mobile stress layout squeezed labels to 47 px. The revised trace retains a minimum node span and confines overflow to the trace region.
- Project purpose quotes a retained README line and cites the line. That documentation does not establish deployment, users, or production storage. Feature journeys can teach exact operations from recognized evidence and expose a source inspection stop when behavior cannot be explained safely.
- The TypeScript request and label normalizer, Python library reduction and historical note filter are repository-specific. The other catalog simulations remain general illustrations. The index does not establish live remote status, runtime execution order, or deployment guarantees.
- Progress and suggestion preferences use browser storage scoped to repository and revision where applicable. Practice and review use the existing workspace learning store. Use separate browser profiles for supervised participants. This milestone adds no multi-account identity system.
