# Studio interface review

The review used the local booking demo and offline browser fixtures. The primary journeys were opening a project, asking a question, reading evidence, comparing revisions and practicing a concept. Both light and dark mode were in scope.

| Area | Friction found | Change |
| --- | --- | --- |
| First use and navigation | The demo showed examples that looked clickable. Project names and revision hashes repeated before the main task. | Use a concrete booking question, a single project selector, a compact revision disclosure and a distinct active page. |
| Dashboard | Empty rule counts looked like progress. Long labels competed with the chart. | Show progress only when rules exist, rank languages by file count and wrap narrow labels. |
| Ask and saved lessons | Long drafts scrolled out of sight. Offline matches looked like an answer and repeated the citations. | Wrap the draft, keep Enter to send and Shift+Enter for a new line, and separate search details from the source buttons. |
| Explore, Code Guide and source | An empty feature view asked users to choose an entry point. The narrow walkthrough could scroll outside its pane. | Point to source search, align the dependency labels and keep walkthrough content in the scrolling region. |
| Changes and tracked rules | The demo requested an unavailable Git commit. Dates were clipped and evidence links lost contrast in dark mode. | Route demo users to sample rules, keep dates inside the timeline and give source comparisons more space and consistent surfaces. |
| Learn | Progress, practice and quiz controls competed for attention. Lesson return paths were unclear. | Group progress with reviews, expand quiz controls on demand and label the route back to the originating section. |
| Settings and providers | Project deletion appeared beside general setup. Endpoint and model controls crowded narrow screens. | Identify the affected project, separate deletion visually and improve field contrast, selection and keyboard focus. |

## Reproduce the layout checks

Use an isolated, freshly migrated local instance with sharing disabled. The first command creates demo data and records a practice attempt. The second reuses its two revisions.

```sh
python apps/web/tests/beta_demo_browser.py
python apps/web/tests/workspace_layout_browser.py
```

The layout check measures horizontal overflow on nine views at 320, 390, 768 and 1280 CSS pixels in both themes. It also checks date placement and the Explore tab row. The guide readability test checks contrast on the change evidence surfaces. The source drawer test covers focus trapping, pagination, scroll containment and recovery from missing or failed source requests.

These checks use Chromium. Live provider responses, other browser engines, screen readers and observed first-time user sessions remain outside this review.
