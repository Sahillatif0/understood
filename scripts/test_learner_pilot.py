"""Exercise the pilot with synthetic input in a temporary folder only."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import learner_pilot as pilot


class PilotTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        directory = patch.object(pilot, "DIRECTORY", self.path)
        directory.start()
        self.addCleanup(directory.stop)
        output = redirect_stdout(io.StringIO())
        self.out = output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_consent_and_empty_report(self):
        with patch("builtins.input", return_value="n"):
            pilot.start("beginner")
        self.assertFalse(list(self.path.iterdir()))
        pilot.report()
        self.assertIn("unverified", self.out.getvalue())

    def test_first_attempts_reasons_and_delayed_scoring(self):
        with patch(
            "builtins.input", side_effect=["y", "y", "y", "n", "y", "y", "y", "y"]
        ):
            pilot.start("experienced")
        (path,) = self.path.glob("*.json")
        with self.assertRaisesRegex(ValueError, "24 hours"):
            pilot.follow_up(path.stem)
        record = json.loads(path.read_text())
        self.assertEqual(
            set(record),
            {"cohort", "order", "baseline", "immediate", "source", "completed"},
        )
        record["completed"] = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
        path.write_text(json.dumps(record))
        with patch("builtins.input", return_value="n"):
            pilot.follow_up(path.stem)
        self.assertNotIn("delayed", json.loads(path.read_text()))
        with patch("builtins.input", return_value="y"):
            pilot.follow_up(path.stem)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            pilot.follow_up(path.stem)
        pilot.report()
        output = self.out.getvalue()
        self.assertIn("baseline passed 0/1", output)
        self.assertIn("immediate passed 1/1", output)
        self.assertIn("delayed passed 1/1", output)

    def test_return_codes_are_not_paths(self):
        with self.assertRaisesRegex(ValueError, "Invalid return code"):
            pilot.follow_up("../something")
