"""Reproducibility checks for the local rehearsal and the future website."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from briefing import replays
from briefing.sources import FIXTURES


class ReplayTests(unittest.TestCase):
    def test_c17_each_shipped_step_reproduces_offline(self):
        with TemporaryDirectory() as tmp, patch("socket.socket", side_effect=AssertionError):
            folder = Path(tmp) / "copy"
            replays.export(folder)
            shipped = FIXTURES.parent / "examples" / "replays"
            self.assertEqual({p.stem for p in shipped.glob("*.json")}, set(replays.CASES))
            for case in replays.CASES:
                name = case + ".json"
                content = (folder / name).read_bytes()
                self.assertEqual(content, (shipped / name).read_bytes(), case)
                data = json.loads(content)
                self.assertEqual(data["case"], case)
                ids = [step["id"] for step in data["steps"]]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertNotIn(str(FIXTURES).encode(), content)
                self.assertNotIn(str(folder).encode(), content)

    def test_c17_cli_does_not_echo_the_local_export_path(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "local-only-marker"
            result = subprocess.run(
                [sys.executable, "-B", "-S", "-m", "briefing", "export", str(folder)],
                cwd=FIXTURES.parent, timeout=20, capture_output=True, check=True,
            )
            self.assertEqual(len(list(folder.glob("*.json"))), len(replays.CASES))
            self.assertNotIn(b"local-only-marker", result.stdout + result.stderr)
            self.assertIn(b"fictional scenarios", result.stdout)

    def test_c17_customized_source_text_is_not_exported(self):
        with TemporaryDirectory() as tmp:
            inputs = Path(tmp) / "inputs"
            shutil.copytree(FIXTURES, inputs)
            bulletin = inputs / "bulletin.json"
            calendar = inputs / "calendar.csv"
            for file in (bulletin, calendar):
                value = file.read_text(encoding="utf-8").replace(
                    "Introduction to design", "LOCAL_ONLY_TEST_MARKER"
                )
                file.write_text(value, encoding="utf-8")
            with patch.object(replays, "FIXTURES", inputs):
                trace = replays.scenario("normal")
                self.assertNotIn("LOCAL_ONLY_TEST_MARKER", json.dumps(trace))
                edited = calendar.read_text(encoding="utf-8").replace("C-24", "LOCAL_ONLY_TEST_MARKER")
                calendar.write_text(edited, encoding="utf-8")
                with self.assertRaises(ValueError):
                    replays.export(Path(tmp) / "bad-export")
                self.assertFalse((Path(tmp) / "bad-export").exists())

    def test_c17_export_leaves_existing_directory_alone(self):
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "normal.json"
            target.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                replays.export(tmp)
            self.assertEqual(target.read_bytes(), b"keep")

    def test_branch_points_preserve_the_same_prior_evidence(self):
        steps = {case: replays.scenario(case)["steps"] for case in replays.CASES}
        lost = steps["lost-reply"]
        for case, length in (("normal", 4), ("discard", 3), ("unavailable", 5),
                             ("edited", 4), ("blocked-retry", 5)):
            self.assertEqual(steps[case][:length], lost[:length], case)
        self.assertEqual(lost[4]["state"], "pending")
        self.assertEqual(lost[4]["observer"], {"calls": 1, "received": 1, "confirmed": 0})
        self.assertEqual(lost[5]["state"], "confirmed")
        self.assertEqual(steps["unavailable"][-1]["state"], "pending")
        self.assertEqual(steps["incomplete-empty"][0]["reason"], "incomplete")
        self.assertEqual(steps["empty"][0]["reason"], "no_notices")
        self.assertEqual(steps["edited"][-1]["notice"]["version"], 2)
        for case in ("discard", "edited"):
            self.assertEqual(steps[case][-1]["observer"]["calls"], 0)
        self.assertEqual(steps["blocked-retry"][5]["request"], "E1")
        self.assertEqual(steps["blocked-retry"][6]["reason"], "send_blocked")
        for case in ("normal", "lost-reply", "blocked-retry"):
            self.assertEqual(steps[case][-1]["observer"],
                             {"calls": 1, "received": 1, "confirmed": 1})
