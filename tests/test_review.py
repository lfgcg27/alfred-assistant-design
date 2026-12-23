"""Acceptance checks for the local reading stage, C01 to C11."""

import csv
import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from briefing import review as engine
from briefing.review import review, show
from briefing.sources import FIELDS, FIXTURES


def notice(ref, code="C-17", title="Training", published="2030-04-15T08:04:00Z",
           deadline="2030-04-18T16:00:00Z"):
    return dict(ref=ref, code=code, title=title, published=published, deadline=deadline)


TODAY = "2030-04-15T14:00:00Z"


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "work"
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()

    def files(self, bulletin=(), calendar=()):
        (self.inputs / "bulletin.json").write_text(json.dumps(bulletin), encoding="utf-8")
        with (self.inputs / "calendar.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(calendar)

    def run_read(self, request="R1", **kwargs):
        return review(self.work, request, inputs=self.inputs, **kwargs)

    def sql(self, query):
        with closing(sqlite3.connect(self.work / "review.sqlite3")) as db:
            return db.execute(query).fetchall()

    def test_c01_resume_reads_only_the_pending_page(self):
        first = review(self.work, "R1", fail="calendar:2")
        self.assertEqual((first["references"], len(first["notices"])), (2, 1))
        self.assertEqual(first["decision"], "incomplete")
        self.assertEqual(first["sources"]["calendar"]["next_page"], 2)
        with patch.object(engine, "read_page", wraps=engine.read_page) as reader:
            second = review(self.work, "R2")
        reader.assert_called_once()
        self.assertEqual(reader.call_args.args[1:], (2, 1))
        self.assertEqual(second["pages"], [{"source": "calendar", "page": 2, "outcome": "complete"}])
        self.assertEqual((second["references"], len(second["notices"])), (3, 2))
        self.assertTrue(second["complete"])
        self.assertEqual(second["candidate"], "C-24")
        self.assertEqual(second["notices"][1]["evidence"][0]["request_id"], "R2")

    def test_c02_replay_is_historical_even_after_new_attempt(self):
        first = review(self.work, "R1", fail="calendar:2")
        with patch.object(engine, "_snapshot", side_effect=AssertionError):
            self.assertEqual(review(self.work, "R1", fail="calendar:2"), first)
        review(self.work, "R2")
        before = self.sql("SELECT * FROM events")
        with patch.object(engine, "_snapshot", side_effect=AssertionError):
            self.assertEqual(show(self.work, "R1"), first)
            self.assertEqual(review(self.work, "R1", fail="calendar:2"), first)
        self.assertEqual(self.sql("SELECT * FROM events"), before)
        with self.assertRaises(ValueError):
            review(self.work, "R1", start="2030-04-15T07:00:00Z", fail="calendar:2")
        with self.assertRaises(ValueError):
            review(self.work, "R1")
        with self.assertRaises(ValueError):
            show(self.work, "unknown")

    def crash(self, function, after_calls):
        # The child alone exits abruptly, leaving SQLite to recover on reopening.
        script = """
import os, sys
from pathlib import Path
import briefing.review as engine
work, inputs, function, count = sys.argv[1:]
original = getattr(engine, function)
calls = 0

def stop(*args, **kwargs):
    global calls
    if int(count) == 0:
        os._exit(73)
    result = original(*args, **kwargs)
    calls += 1
    if calls == int(count):
        os._exit(73)
    return result

setattr(engine, function, stop)
engine.review(Path(work), "R1", inputs=Path(inputs), page_size=3)
"""
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c", script, str(self.work), str(self.inputs),
             function, str(after_calls)], cwd=FIXTURES.parent, timeout=15, capture_output=True,
        )
        self.assertEqual(result.returncode, 73, result.stderr)

    def test_c03_restart_before_the_first_commit(self):
        self.files([notice("B", deadline=TODAY)])
        for calls in (0, 1):
            with self.subTest(after_register=calls):
                self.work = self.root / f"work-{calls}"
                self.crash("_register", calls)
                self.assertFalse(self.work.exists())
                result = self.run_read(page_size=3)
                self.assertEqual(result["candidate"], "C-17")
                self.assertEqual(self.sql("SELECT id FROM requests"), [("R1",)])
                self.assertEqual(self.sql("SELECT COUNT(*) FROM evidence"), [(1,)])
                self.assertEqual(self.sql("PRAGMA integrity_check"), [("ok",)])

    def test_c03_first_commit_preserves_a_destination_created_midway(self):
        self.files()
        register = engine._register
        other = self.work / "keep.txt"

        def create_destination(*args, **kwargs):
            result = register(*args, **kwargs)
            self.work.mkdir(exist_ok=True)
            other.write_bytes(b"keep")
            return result

        with patch.object(engine, "_register", create_destination):
            with self.assertRaisesRegex(ValueError, "Unexpected review destination"):
                self.run_read()
        self.assertEqual(list(self.work.iterdir()), [other])
        self.assertEqual(other.read_bytes(), b"keep")

    def test_c03_crash_after_second_insert_rolls_back_whole_page(self):
        self.files([notice(str(i)) for i in range(3)])
        self.crash("_store_row", 2)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM evidence"), [(0,)])
        self.assertEqual(self.sql("SELECT next_page FROM sources WHERE name='bulletin'"), [(1,)])
        with self.assertRaisesRegex(ValueError, "R1"):
            self.run_read("R2", page_size=3)
        self.files([notice("modified")])
        with self.assertRaisesRegex(ValueError, "contents changed"):
            self.run_read(page_size=3)
        self.files([notice(str(i)) for i in range(3)])
        result = self.run_read(page_size=3)
        self.assertEqual(result["references"], 3)
        self.assertEqual(self.sql("PRAGMA integrity_check"), [("ok",)])

    def test_c03_crash_after_cursor_write_rolls_back_the_event_too(self):
        self.files([notice(str(i)) for i in range(3)])
        self.crash("_event", 1)
        self.assertEqual(self.sql("SELECT * FROM events"), [])
        self.assertEqual(self.sql("SELECT * FROM evidence"), [])
        self.assertEqual(self.run_read(page_size=3)["references"], 3)

    def test_c04_crash_before_summary_does_not_read_confirmed_pages(self):
        self.files([notice("B")], [notice("A")])
        self.crash("_finish", 0)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM evidence"), [(2,)])
        with patch.object(engine, "_snapshot", side_effect=AssertionError):
            result = self.run_read(page_size=3)
        self.assertEqual(result["references"], 2)
        self.assertEqual(len(result["notices"]), 1)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM events WHERE source IS NULL"), [(1,)])

    def test_c02_crash_after_summary_preserves_response(self):
        self.files([notice("B")])
        self.crash("_finish", 1)
        with patch.object(engine, "_snapshot", side_effect=AssertionError):
            self.assertEqual(self.run_read(page_size=3), show(self.work, "R1"))

    def test_c05_changed_layout_or_snapshot_cannot_move_a_checkpoint(self):
        rows = [notice("A1"), notice("A2"), notice("A3")]
        self.files(calendar=rows)
        original = self.run_read(fail="calendar:2")
        with self.assertRaises(ValueError):
            self.run_read("R2", page_size=2)
        for changed in ([rows[0], rows[2], rows[1]], [*rows[:2], notice("A3", "C-09")]):
            self.files(calendar=changed)
            with self.assertRaisesRegex(ValueError, "contents changed"):
                self.run_read("R2")
        self.assertEqual(show(self.work, "R1"), original)
        self.files(calendar=rows)
        self.assertEqual(self.run_read("R2")["references"], 3)

    def test_c06_identity_preserves_codes_and_distinct_references(self):
        row = notice("B", " C-17 ")
        self.files([row, row, notice("C", "C-017"), notice("D", "c-17")],
                   [notice("B", "C-17", published="2030-04-15T08:20:00Z")])
        result = self.run_read()
        self.assertEqual(result["references"], 4)
        self.assertEqual(result["conflicts"], [])
        self.assertEqual([n["code"] for n in result["notices"]], ["C-017", "C-17", "c-17"])
        self.assertEqual(len(result["notices"][1]["evidence"]), 2)

    def test_c07_conflict_is_independent_of_order(self):
        for i, variant in enumerate([notice("A", deadline=TODAY), notice("A", title="Different")]):
            for j, pair in enumerate([(notice("B"), variant), (variant, notice("B"))]):
                self.files([pair[0]], [pair[1]])
                result = review(self.root / f"case{i}{j}", "R1", inputs=self.inputs)
                self.assertEqual(result["decision"], "review_required")
                self.assertTrue(result["complete"])
                self.assertEqual(result["conflicts"], ["C-17"])
                self.assertEqual(len(result["notices"][0]["evidence"]), 2)
                self.assertIsNone(result["candidate"])

    def test_c08_two_zeros_have_different_meanings(self):
        self.files()
        failed = self.run_read(fail="calendar:1")
        empty = self.run_read("R2")
        self.assertEqual((failed["references"], empty["references"]), (0, 0))
        self.assertEqual((failed["decision"], empty["decision"]), ("incomplete", "no_notices"))

    def test_c09_invalid_row_discards_its_page_only(self):
        for i, invalid in enumerate([notice("D", ""), notice("D", published="tomorrow"),
                                     notice("A", title="Changed"), notice("D", deadline="2030-04-18")]):
            self.files([notice("A"), notice("B"), notice("C"), invalid], [notice("F")])
            result = review(self.root / f"case{i}", "R1", inputs=self.inputs, page_size=2)
            self.assertEqual(result["references"], 3)
            self.assertEqual(result["sources"]["bulletin"]["next_page"], 2)
            self.assertIn("Row 4", result["sources"]["bulletin"]["error"])
            self.assertEqual(result["decision"], "incomplete")

    def test_c09_broken_source_does_not_erase_the_other(self):
        for i, (filename, raw) in enumerate([("calendar.csv", b""), ("bulletin.json", b"{"),
                                              ("calendar.csv", b"\xff")]):
            self.files([notice("B")], [notice("A")])
            (self.inputs / filename).write_bytes(raw)
            result = review(self.root / f"case{i}", "R1", inputs=self.inputs)
            self.assertEqual(result["references"], 1)
            self.assertEqual(result["decision"], "incomplete")

    def test_c09_fractional_seconds_in_a_source_block_the_page(self):
        cases = (("published", "08:00:00.100000"), ("published", "10:00:00.500000"),
                 ("deadline", "10:00:00.500000"), ("deadline", "14:00:00.100000"),
                 ("deadline", "14:00:00.5"))
        for i, (field, time) in enumerate(cases):
            with self.subTest(field=field, time=time):
                row = notice("B", deadline=TODAY)
                row[field] = f"2030-04-15T{time}Z"
                self.files([row])
                result = review(self.root / f"case{i}", "R1", inputs=self.inputs)
                self.assertEqual(result["decision"], "incomplete")
                self.assertEqual(result["references"], 0)
                self.assertIsNone(result["candidate"])
                self.assertIn(field, result["sources"]["bulletin"]["error"])

    def test_c10_fractional_window_is_rejected_before_startup(self):
        self.files()
        for field in ("start", "now"):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                    self.run_read(**{field: "2030-04-15T09:00:00.500000Z"})
                self.assertFalse(self.work.exists())

    def test_c10_publication_window_and_deadlines_use_different_bounds(self):
        self.files([
            notice("1", "A", published=engine.START, deadline=engine.NOW),
            notice("2", "B", published=engine.NOW, deadline=TODAY),
            notice("3", "C", deadline="2030-04-16T00:00:00Z"),
            notice("4", "D", published="2030-04-15T07:59:59Z", deadline=TODAY),
            notice("5", "E", published="2030-04-15T09:59:59Z", deadline="2030-04-15T23:59:59Z"),
        ])
        result = self.run_read()
        self.assertEqual([n["code"] for n in result["notices"]], ["A", "C", "E"])
        self.assertEqual(result["due_today"], ["E"])

    def test_c11_no_deadline_is_different_from_no_activity(self):
        self.files([notice("X")])
        self.assertEqual(self.run_read()["decision"], "nothing_due_today")

    def test_c11_a_provisional_candidate_cannot_be_selected(self):
        self.files([notice("A", "C-24", deadline=TODAY)], [notice("B", "C-25", deadline=TODAY)])
        first = self.run_read(fail="calendar:1")
        self.assertEqual(first["due_today"], ["C-24"])
        self.assertIsNone(first["candidate"])
        result = self.run_read("R2")
        self.assertEqual(result["due_today"], ["C-24", "C-25"])
        self.assertEqual(result["decision"], "review_required")
        self.assertIsNone(result["candidate"])

    def test_c09_duplicate_json_field_affects_only_its_page(self):
        self.files()
        bad = '{"code":"C-00",' + json.dumps(notice("B2"))[1:]
        text = "[" + json.dumps(notice("B1")) + "," + bad + "]"
        (self.inputs / "bulletin.json").write_text(text, encoding="utf-8")
        result = self.run_read()
        self.assertIn("Row 2", result["sources"]["bulletin"]["error"])
        self.assertEqual(result["references"], 1)
        self.assertEqual(result["sources"]["bulletin"]["next_page"], 2)

    def test_c09_malformed_csv_row_blocks_its_own_page(self):
        self.files(calendar=[notice("A")])
        with (self.inputs / "calendar.csv").open("a", encoding="utf-8") as file:
            file.write("short,row\n")
        result = self.run_read()
        self.assertEqual(result["references"], 1)
        self.assertEqual(result["sources"]["calendar"]["next_page"], 2)
        self.assertIsNone(result["candidate"])

    def test_c10_a_row_outside_the_window_is_not_a_current_observation(self):
        self.files([notice("X", title="Old", published="2030-04-15T07:59:59Z")],
                   [notice("Y", deadline=TODAY)])
        result = self.run_read()
        self.assertEqual(result["candidate"], "C-17")
        self.assertEqual(result["references"], 1)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM evidence"), [(2,)])

    def test_cli_separate_processes_keep_original_response(self):
        def run(*args):
            proc = subprocess.run(
                [sys.executable, "-B", "-S", "-m", "briefing", *args, "--json"],
                cwd=FIXTURES.parent, timeout=15, check=True, capture_output=True,
            )
            return json.loads(proc.stdout)

        first = run("review", str(self.work), "R1", "--fail", "calendar:2")
        second = run("review", str(self.work), "R2")
        self.assertEqual(first, run("show", str(self.work), "R1"))
        self.assertEqual(run("demo"), [first, second])
        self.assertNotIn(str(self.work), str(first))
