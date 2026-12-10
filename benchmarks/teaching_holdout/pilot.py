"""Verify pinned pilot evidence offline. Emit identifiers and packet hashes only."""

import argparse
import json
import subprocess
from pathlib import Path

from prepare import prepare


def materialize(case, checkout):
    evidence = []
    for row in case["evidence"]:
        revision, path = row["revision"], row["path"]
        source = subprocess.check_output(
            ["git", "-c", f"safe.directory={checkout.as_posix()}", "-C", str(checkout),
             "show", f"{revision}:{path}"]
        ).decode("utf-8").splitlines()
        first, last = row["first"], row["last"]
        if not 1 <= first <= last <= len(source):
            raise ValueError(f"{case['id']}: invalid range {path}:{first}-{last}")
        evidence.append({
            **{field: row[field] for field in ("key", "revision", "path", "first", "last")}, "source": "\n".join(source[first - 1:last]) + "\n",
        })
    return prepare({"id": case["id"], "question": case["question"], "evidence": evidence})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for repo in ("MyPortfolio", "TuraVil", "Understood"):
        parser.add_argument(f"--{repo.lower()}", type=Path, required=True)
    parser.add_argument("--haqdaar", type=Path, help="verify the additional repo-disjoint case")
    paths = vars(parser.parse_args())
    cases = json.loads(Path(__file__).with_name("pilot_cases.json").read_text("utf-8"))
    hashes = dict(
        line.split()[::-1]
        for line in Path(__file__).with_name("pilot.sha256").read_text("ascii").splitlines()
    )
    if paths["haqdaar"] is not None:
        folder = Path(__file__).parent
        extra = json.loads((folder / "unseen_haqdaar_case.json").read_text("utf-8"))
        digest, case_id = (folder / "unseen_haqdaar.sha256").read_text("ascii").split()
        cases.append(extra)
        hashes[case_id] = digest
    if set(hashes) != {case["id"] for case in cases}:
        raise ValueError("pilot case IDs differ from frozen hashes")
    for case in cases:
        checkout = paths[case["repository"].lower()].resolve()
        packet, digest = materialize(case, checkout)
        if digest != hashes[case["id"]]:
            raise ValueError(f"{case['id']}: frozen packet hash differs")
        print(case["id"], len(packet["evidence"]), digest)


if __name__ == "__main__":
    main()
