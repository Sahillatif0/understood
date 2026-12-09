"""Print a deterministic teaching test packet; never dispatch or include the rubric."""

import argparse
import hashlib
import json
from pathlib import Path


def prepare(case: dict) -> tuple[dict, str]:
    packet = {key: case[key] for key in ("id", "question", "evidence")}
    encoded = json.dumps(packet, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return packet, hashlib.sha256(encoded).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", help="A case identifier, or 'list'.")
    args = parser.parse_args()
    cases = json.loads(
        Path(__file__).with_name("cases.json").read_text(encoding="utf-8")
    )
    if args.case == "list":
        print("\n".join(case["id"] for case in cases))
        return
    for case in cases:
        if case["id"] == args.case:
            packet, digest = prepare(case)
            print(
                json.dumps(
                    {"packet": packet, "sha256": digest}, ensure_ascii=False, indent=2
                )
            )
            return
    parser.error(f"unknown case: {args.case}")


if __name__ == "__main__":
    main()
