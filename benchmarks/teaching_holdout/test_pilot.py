"""Verify the local pilot rubric and that nested grading labels stay out of packets."""

import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from pilot import materialize


class PilotTest(TestCase):
    def test_rubric_matches_every_case_and_citation(self):
        root = Path(__file__).parent
        cases = json.loads((root / "pilot_cases.json").read_text("utf-8"))
        rubric = json.loads((root / "pilot_rubric.json").read_text("utf-8"))
        self.assertCountEqual([case["id"] for case in cases], rubric.keys())
        for case in cases:
            criteria = rubric[case["id"]]
            with self.subTest(case=case["id"]):
                self.assertCountEqual(criteria["required_citations"],
                                      [ref["key"] for ref in case["evidence"]])
                self.assertTrue(criteria["must_support"])
                self.assertTrue(criteria["must_not_claim"])

    @patch("pilot.subprocess.check_output", return_value=b"one\ntwo\nthree\n")
    def test_only_selected_lines_and_public_fields_enter_packet(self, _git):
        ref = dict(key="ref", path="file.py", revision="a" * 40, first=2, last=2)
        case = dict(id="holdout", question="What is on line two?", evidence=[ref])
        packet, digest = materialize(case, Path.cwd())
        self.assertEqual(packet["evidence"], [dict(ref, source="two\n")])
        case["grading"] = "private rubric"
        ref["expected_claim"] = "private label"
        self.assertEqual(materialize(case, Path.cwd()), (packet, digest))
        ref["last"] = 4
        with self.assertRaisesRegex(ValueError, "invalid range"):
            materialize(case, Path.cwd())
