# Review tracked rules

Save a rule with its supporting code, then check it after the next index. For example, a booking may require at least an hour of notice.

1. In **Ask**, open a citation and select **Track rule**. To start manually, open **Changes**, choose **Tracked Rules**, then **New rule**.
2. Write the expected behavior and a concrete input/outcome. Optionally record
   a test path or link. Narrow the suggested lines, preview the exact source,
   confirm it supports the rule, and save.
3. Re-index after a change. In **Tracked Rules**, choose a newer indexed
   snapshot and select **Compare evidence**, or use **Compare all with latest**
   to check every eligible watch against the newest published snapshot.
4. If the excerpt appears exactly once in the same file and no direct dependency change is detected, Understood
   shows its current lines without flagging it for review. Changed, missing,
   and duplicate excerpts get **Needs review**. Nearby lines are only a hint.
5. Select **Review newer snapshot**, choose the review outcome, and confirm a
   new source range. The original expectation and excerpt remain in history.
   **Export Markdown** downloads the full history with commit and source
   identifiers for a teammate or coding agent. Check the excerpts before sharing.

## Try it on FAST Timetable

Use the public `Sahillatif0/Fast-Timetable` history in a local checkout (do not
change your primary working branch). Index `c9db83d623c5e350f97f4a591425013bffb27aac`
first, then index `b113a01ef37a7ac2de8e52740eff096d7e6cc45f` as a newer snapshot
of that same checkout. Both examples use `src/component/Timetable.js`:

| Watch | Original lines | Expected result |
| --- | --- | --- |
| Saved-class matching: saved BCS-7 matches BCS-7A | 76–78 | Needs review. The newer logic uses normalized equality so BCS-7 no longer matches BCS-7A. |
| Free-text class search: the query can match a substring | 79 | Evidence unchanged. That exact line is now at 83. |

Comparisons check exact lines in one file and flag changes to its directly linked files, including added and removed dependencies. Up to 20 paths are shown. A dependency can affect unrelated lines, and indirect or unresolved dependencies can be missed. Review the source and run relevant tests separately. Rules and excerpts are stored in this browser per project. Export history before deleting a project.

For a pilot, ask developers to save three important behaviors on one active
repository and use the watchlist on their next change. Record how many reviews
are useful versus false alarms, how quickly teammates verify a change, and
whether they add or revisit rules without prompting. Test this before adding
GitHub notifications or shared storage.
