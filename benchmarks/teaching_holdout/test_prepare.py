"""Guard the offline packet/rubric boundary."""

import json
from pathlib import Path
from unittest import TestCase

from prepare import prepare

CASES = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))


class PrepareTest(TestCase):
    def test_packets_are_stable_and_do_not_include_grading(self):
        self.assertEqual(len({case["id"] for case in CASES}), len(CASES))
        for case in CASES:
            with self.subTest(case=case["id"]):
                packet, digest = prepare(case)
                self.assertEqual(packet.keys(), {"id", "question", "evidence"})
                self.assertEqual(
                    prepare(case | {"grading": {"canary": "not model input"}}),
                    (packet, digest),
                )
                self.assertNotEqual(
                    prepare(case | {"question": case["question"] + "?"})[1], digest
                )
                self.assertEqual(
                    len({row["key"] for row in packet["evidence"]}),
                    len(packet["evidence"]),
                )
                self.assertTrue(
                    all(
                        set(row) == {"key", "path", "revision", "source"}
                        for row in packet["evidence"]
                    )
                )

    def test_comparison_preserves_both_revisions_and_one_path(self):
        case = next(case for case in CASES if case["id"] == "retry-default-change")
        rows = prepare(case)[0]["evidence"]
        self.assertEqual({row["revision"] for row in rows}, {"before", "after"})
        self.assertEqual({row["path"] for row in rows}, {"retry.py"})
