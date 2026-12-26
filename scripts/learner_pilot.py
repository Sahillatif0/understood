"""Offline, facilitator-scored learning pilot for the built-in booking demo."""

import argparse
import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[1] / "artifacts" / "learner-pilot"
COHORTS = ("beginner", "experienced")
# Alternate two matched tasks. Keep delayed cases unseen until the return visit.
TASKS = (
    "Compare a booking 45 minutes ahead with a group of 6, before and after the update.",
    "Compare a booking 50 minutes ahead with a group of 7, before and after the update.",
)
DELAYED = "Compare a booking exactly 30 minutes ahead with a group of 2.5, before and after the update."


def score(task):
    print(task)
    print("Ask separately about time and group size. Ask why each decision holds.")
    return {
        name: input(f"{name} correct without help? [y/N] ").strip().lower() == "y"
        for name in ("time", "size", "reason")
    }


def consent():
    print(
        "Participation is voluntary. No names, source or written answers are collected."
    )
    print(
        "Store a random code, cohort, task order, UTC times and scores on this computer."
    )
    return (
        input("Has the participant agreed to this session? [y/N] ").strip().lower()
        == "y"
    )


def start(cohort):
    if not consent():
        return
    order = secrets.randbelow(2)
    print("Before opening the demo, ask for an initial prediction.")
    baseline = score(TASKS[order])
    print("Now explore the booking demo and its sample update. Locate both rules.")
    source = (
        input("Found both source rules and revisions unaided? [y/N] ").strip().lower()
        == "y"
    )
    print("Close the demo before the next task.")
    immediate = score(TASKS[1 - order])
    record = dict(
        cohort=cohort,
        order=order,
        baseline=baseline,
        source=source,
        immediate=immediate,
        completed=datetime.now(UTC).isoformat(),
    )
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    code = secrets.token_hex(6)
    with (DIRECTORY / f"{code}.json").open("x", encoding="utf-8") as file:
        json.dump(record, file)
    print(f"Return after at least 24 hours with code {code}.")


def follow_up(code):
    if len(code) != 12 or any(c not in "0123456789abcdef" for c in code):
        raise ValueError("Invalid return code")
    path = DIRECTORY / f"{code}.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    if "delayed" in record:
        raise ValueError("Return visit already recorded")
    if datetime.now(UTC) < datetime.fromisoformat(record["completed"]) + timedelta(
        hours=24
    ):
        raise ValueError("Wait at least 24 hours after the initial session")
    if consent():
        print("Keep the app closed. Do not show the previous tasks.")
        record["delayed"] = score(DELAYED)
        record["returned"] = datetime.now(UTC).isoformat()
        temp = path.with_suffix(".tmp")
        with temp.open("x", encoding="utf-8") as file:
            json.dump(record, file)
        temp.replace(path)
        print("Return visit recorded.")


def report():
    rows = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in DIRECTORY.glob("*.json")
    ]
    if not rows:
        print("No participant sessions recorded. Learning effectiveness is unverified.")
    for cohort in COHORTS:
        group = [r for r in rows if r["cohort"] == cohort]
        if not group:
            continue
        print(
            f"{cohort} participants {len(group)}, source found {sum(r['source'] for r in group)}"
        )
        for phase in ("baseline", "immediate", "delayed"):
            results = [row[phase] for row in group if phase in row]
            passed = sum(
                all(item[key] for key in ("time", "size", "reason")) for item in results
            )
            print(
                f"  {phase} passed {passed}/{len(results)}"
                if results
                else f"  {phase} pending"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--start", choices=COHORTS)
    action.add_argument("--return-code")
    action.add_argument("--report", action="store_true")
    args = parser.parse_args()
    try:
        if args.start:
            start(args.start)
        elif args.return_code is not None:
            follow_up(args.return_code)
        else:
            report()
    except (OSError, ValueError) as error:
        parser.error(str(error))
