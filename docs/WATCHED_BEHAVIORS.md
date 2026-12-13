# Pilot: Watch a behavior

Understood records a team's expected behavior and the code it was based on.
Use a coding agent to investigate or implement a change. Use the watchlist to
revisit what you previously verified, against the revision you have now.

1. Import or open a repository. In **Ask codebase**, open a citation and select
   **Watch this behavior**. You can also open **Watched Behaviors** from the project navigation and select **New
   watched behavior**.
2. Write the expected behavior and a concrete input/outcome. Optionally record
   a test path or link. Narrow the suggested lines, preview the exact source,
   confirm it supports the rule, and save.
3. Re-index after a change. In **Watched Behaviors**, choose a newer indexed
   snapshot and select **Compare evidence**, or use **Compare all with latest**
   to check every eligible watch against the newest published snapshot.
4. If the original excerpt appears exactly once in the same file, Understood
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

The comparison does not prove behavior: unchanged code can call a changed
helper, and changed code can implement the same behavior. This pilot matches
text in one path, not across dependencies or renames. Missing or duplicate
evidence needs human review, and tests are referenced but not run. Rules are
browser-local, per repository. No automatic notifications, shared accounts,
external writes, or generation calls.

For a pilot, ask developers to save three important behaviors on one active
repository and use the watchlist on their next change. Record how many reviews
are useful versus false alarms, how quickly teammates verify a change, and
whether they add or revisit rules without prompting. Test this before adding
GitHub notifications or shared storage.
