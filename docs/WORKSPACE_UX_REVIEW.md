# Understood workspace redesign

The Field Guide uses a forest frame and a quiet, warm reading surface. Today has one recommended action. Understand leads with the lesson; architecture, technology and the full stack of raw excerpts remain available on demand. Changes and Knowledge keep their distinct jobs and use the same navigation, sizing and type hierarchy. The repository picker, import, search, theme and settings remain accessible on a phone. The Engineering workspace still exposes files, dependencies and search without requiring the learner to finish a lesson.

Design guidance used: the installed design-taste-frontend skill for layout, type hierarchy and reducing card clutter, and the accessibility audit skill for focus, keyboard, touch targets and viewport checks. No new runtime dependency or provider setting.

## What changed after the first visual check

- The lesson surfaced a full code listing even when evidence was already cited next to the explanation. Grounded lessons now keep those citations visible and let the reader unfold the full excerpt list. Excerpt fallback and plain source search still show the raw results immediately.
- Project architecture and technology competed with the first walkthrough. They now share one disclosure, with a working jump from the existing technical investigation action.
- The phone toolbar now keeps 44px controls and the settings popover within the viewport. Long source paths wrap within the lesson rather than pushing its layout sideways.

## Reproduce

From the repo root, with web dependencies, Python Playwright and Chromium available:

```sh
python apps/web/tests/v45_workspace_citation_browser.py --chromium /path/to/chromium --output ./ux-review
python apps/web/tests/v45_prediction_browser.py --chromium /path/to/chromium --output ./ux-prediction
```

The Workspace fixture covers widths 320, 390, 701, 768, 1280 and 1440 CSS pixels. It exercises tab navigation, light/dark themes, mobile Settings and import form, a saved explanation, keyboard/touch prediction, the architecture and excerpt disclosures, and a jump to the exact source file and line. The prediction fixture also exercises reduced-motion trace playback, depth changes and a second case. Both block external requests. These are application UI tests against fixtures, not evidence of live model quality, a completed new repository import, cross-browser compatibility or real learner outcomes. A supervised learner pilot and a full independent accessibility audit remain open.
