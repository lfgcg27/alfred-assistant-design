"""State transitions and real process stops for the simulated inbox."""

import json
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from briefing.delivery import TEAM, act, observe, status
from briefing.review import review
from briefing.sources import FIXTURES


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name) / "session"
        review(self.work, "R1", fail="calendar:2")

    def draft(self):
        review(self.work, "R2")
        draft = act(self.work, "draft", "D1")
        self.assertEqual(draft["recipient"], TEAM)
        self.assertEqual(draft["body"], "C-24 closes today at 14:00 UTC.")
        self.assertEqual(draft["review_id"], "R2")
        return draft

    def approve(self):
        self.draft()
        return act(self.work, "approve", "P1", version=1)

    def counts(self, calls, received, confirmed):
        self.assertEqual(observe(self.work), {
            "calls": calls, "received": received, "confirmed": confirmed,
        })

    def change(self, statement, params=()):
        """Alter only the disposable test database to simulate a bad record."""
        with closing(sqlite3.connect(self.work / "review.sqlite3")) as db, db:
            db.execute(statement, params)

    def test_c11_draft_requires_a_complete_review(self):
        self.assertEqual(status(self.work)["state"], "no_draft")
        result = act(self.work, "draft", "D0")
        self.assertEqual(result["outcome"], "no_eligible_notice")
        self.assertEqual(status(self.work)["state"], "no_draft")
        self.counts(0, 0, 0)

        self.assertEqual(review(self.work, "R2")["candidate"], "C-24")
        draft = act(self.work, "draft", "D1")
        self.assertEqual(draft["state"], "draft")
        self.assertEqual(draft["review_id"], "R2")
        self.counts(0, 0, 0)

    def test_c12_unapproved_then_discarded(self):
        self.draft()
        blocked = act(self.work, "send", "E0", version=1)
        self.assertEqual(blocked["outcome"], "send_blocked")
        act(self.work, "discard", "X1", version=1)
        act(self.work, "approve", "P1", version=1)
        act(self.work, "send", "E1", version=1)
        act(self.work, "draft", "D2")
        self.assertEqual(status(self.work)["state"], "discarded")
        self.counts(0, 0, 0)

    def test_c13_edit_requires_approval_even_if_text_is_restored(self):
        old = self.approve()
        edit = act(self.work, "edit", "M1", text="New text", version=1)
        self.assertEqual(edit["state"], "draft")
        self.assertEqual(edit["version"], 2)
        act(self.work, "send", "E1", version=2)
        act(self.work, "edit", "M2", version=2, text=old["body"])
        self.assertEqual(act(self.work, "approve", "P1", version=1), old)
        act(self.work, "send", "E2", version=1)
        act(self.work, "send", "E3", version=3)
        self.counts(0, 0, 0)
        act(self.work, "approve", "P2", version=3)
        act(self.work, "send", "E4", version=3)
        self.counts(1, 1, 1)

    def test_c13_replay_cannot_revive_revoked_permission(self):
        old = self.approve()
        act(self.work, "revoke", "X1", version=1)
        self.assertEqual(act(self.work, "approve", "P1", version=1), old)
        self.assertEqual(status(self.work)["state"], "draft")
        act(self.work, "send", "E1", version=2)
        self.counts(0, 0, 0)

    def test_c13_new_read_marks_the_draft_stale_but_keeps_its_history(self):
        original = self.draft()
        review(self.work, "R3")
        self.assertEqual(status(self.work)["state"], "stale_review")
        self.assertEqual(act(self.work, "draft", "D1"), original)
        blocked = act(self.work, "approve", "P1", version=1)
        self.assertEqual(blocked["state"], "stale_review")
        self.counts(0, 0, 0)

    def test_c13_changed_review_needs_new_draft_and_permission(self):
        original = self.approve()
        review(self.work, "R3")
        self.assertEqual(act(self.work, "approve", "P1", version=1), original)
        self.assertEqual(status(self.work)["state"], "stale_review")
        result = act(self.work, "send", "E1", version=1)
        self.assertEqual(result["outcome"], "stale_review")
        self.assertEqual(result["state"], "stale_review")
        new = act(self.work, "draft", "D2")
        self.assertEqual(status(self.work)["state"], "draft")
        self.assertEqual((new["review_id"], new["version"]), ("R3", 2))
        act(self.work, "approve", "P2", version=1)
        act(self.work, "send", "E2", version=2)
        self.counts(0, 0, 0)

    def test_c13_approved_values_are_compared_at_send(self):
        old = self.approve()
        self.change("UPDATE notice SET body='Changed after approval'")
        self.assertEqual(act(self.work, "send", "E1", version=1)["outcome"], "send_blocked")
        self.change("UPDATE notice SET body=?, recipient='Other team'", (old["body"],))
        self.assertEqual(act(self.work, "send", "E2", version=1)["outcome"], "destination_blocked")
        self.counts(0, 0, 0)

    def test_c13_no_approval_for_unlisted_destination(self):
        self.draft()
        self.change("UPDATE notice SET recipient='Other team'")
        self.assertEqual(act(self.work, "approve", "P1", version=1)["outcome"], "destination_blocked")
        self.counts(0, 0, 0)

    def test_c14_double_click_while_delivery_is_pending(self):
        self.approve()
        sent = act(self.work, "send", "E1", version=1, lose_reply=True)
        self.assertEqual(sent["state"], "pending")
        replay = act(self.work, "send", "E1", version=1, lose_reply=True)
        self.assertEqual(replay, sent)
        retry = act(self.work, "send", "E2", version=1)
        self.assertEqual(retry["outcome"], "send_blocked")
        self.assertEqual((retry["delivery_id"], retry["state"]), ("E1", "pending"))
        self.counts(1, 1, 0)

    def test_c14_double_click_and_fresh_request_after_success(self):
        self.approve()
        one = act(self.work, "send", "E1", version=1)
        self.assertEqual(one["state"], "confirmed")
        self.assertEqual(act(self.work, "send", "E1", version=1), one)
        self.assertEqual(act(self.work, "send", "E2", version=1)["outcome"], "send_blocked")
        self.counts(1, 1, 1)

    def test_c14_parameter_changes_and_cross_command_id_reuse(self):
        self.approve()
        with self.assertRaises(ValueError):
            act(self.work, "send", "P1", version=1)
        with self.assertRaises(ValueError):
            act(self.work, "approve", "P1", version=2)
        with self.assertRaises(ValueError):
            act(self.work, "send", "R2", version=1)
        with self.assertRaises(ValueError):
            review(self.work, "P1")
        with self.assertRaises(ValueError):
            act(self.work, "send", "E1", version=1, text="Substitute text")
        self.counts(0, 0, 0)

    def test_c15_new_read_preserves_pending_and_confirmed_delivery(self):
        self.approve()
        act(self.work, "send", "E1", version=1, lose_reply=True)
        review(self.work, "R3")
        self.assertEqual(status(self.work)["state"], "pending")
        self.assertEqual(act(self.work, "verify", "V1")["state"], "confirmed")
        self.assertEqual(status(self.work)["state"], "confirmed")
        self.counts(1, 1, 1)

    def test_c15_lost_reply_and_repeated_checks(self):
        self.approve()
        sent = act(self.work, "send", "E1", version=1, lose_reply=True)
        self.assertEqual(sent["state"], "pending")
        self.counts(1, 1, 0)
        self.assertEqual(act(self.work, "send", "E1", version=1, lose_reply=True), sent)
        act(self.work, "send", "E2", version=1)
        first = act(self.work, "verify", "V1")
        self.assertEqual(first["state"], "confirmed")
        self.assertEqual(act(self.work, "verify", "V1"), first)
        self.assertEqual(act(self.work, "verify", "V2")["outcome"], "already_confirmed")
        self.counts(1, 1, 1)

    def test_c16_unreachable_then_available_history_is_immutable(self):
        self.approve()
        act(self.work, "send", "E1", version=1, lose_reply=True)
        failed = act(self.work, "verify", "V1", unavailable=True)
        self.assertEqual(failed["outcome"], "inbox_unavailable")
        self.assertEqual(act(self.work, "verify", "V1", unavailable=True), failed)
        self.counts(1, 1, 0)
        self.assertEqual(act(self.work, "verify", "V2")["state"], "confirmed")
        self.assertEqual(act(self.work, "verify", "V1", unavailable=True), failed)
        self.assertEqual(status(self.work)["state"], "confirmed")
        self.counts(1, 1, 1)

    def test_c16_receipt_requires_same_id_review_version_destination_and_body(self):
        draft = self.approve()
        act(self.work, "send", "E1", version=1, lose_reply=True)
        payload = [draft[k] for k in ("review_id", "version", "recipient", "body")]
        for i, bad in enumerate(("R1", 2, "Elsewhere", "Different text")):
            copy = payload.copy()
            copy[i] = bad
            self.change("UPDATE inbox SET payload=?", (json.dumps(copy),))
            result = act(self.work, "verify", f"V{i}")
            self.assertEqual(result["outcome"], "receipt_mismatch")
            self.assertEqual(result["state"], "pending")
        self.change("UPDATE inbox SET delivery_id='another',payload=?", (json.dumps(payload),))
        self.assertEqual(act(self.work, "verify", "V5")["outcome"], "receipt_missing")
        self.counts(1, 1, 0)

    def crash(self, after_receive):
        # Abruptly end only the child that owns this temporary exercise.
        script = """
import os, sys
import briefing.delivery as delivery
receive = delivery._receive
def stop(*args):
    if sys.argv[2] == "after":
        receive(*args)
    os._exit(73)
delivery._receive = stop
delivery.act(sys.argv[1], "send", "E1", version=1)
"""
        result = subprocess.run(
            [sys.executable, "-B", "-S", "-c", script, str(self.work),
             "after" if after_receive else "before"],
            cwd=FIXTURES.parent, timeout=15, capture_output=True,
        )
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertEqual(status(self.work)["state"], "pending")
        act(self.work, "send", "E1", version=1)
        act(self.work, "send", "E2", version=1)

    def test_c15_crash_after_inbox_commit(self):
        self.approve()
        self.crash(after_receive=True)
        self.counts(1, 1, 0)
        self.assertEqual(act(self.work, "verify", "V1")["state"], "confirmed")
        self.counts(1, 1, 1)

    def test_c16_crash_after_reservation_before_inbox(self):
        self.approve()
        self.crash(after_receive=False)
        act(self.work, "edit", "M1", version=1, text="Another notice")
        act(self.work, "approve", "P2", version=1)
        result = act(self.work, "verify", "V1")
        self.assertEqual(result["outcome"], "receipt_missing")
        self.assertEqual((result["delivery_id"], result["version"], result["state"]),
                         ("E1", 1, "pending"))
        self.counts(0, 0, 0)

    def test_c16_lookup_failure_is_a_durable_result(self):
        self.approve()
        act(self.work, "send", "E1", version=1, lose_reply=True)
        with patch("briefing.delivery._lookup", side_effect=sqlite3.OperationalError("offline")):
            failed = act(self.work, "verify", "V1")
        self.assertEqual(failed["outcome"], "inbox_unavailable")
        self.assertEqual(act(self.work, "verify", "V1"), failed)
        self.counts(1, 1, 0)
        self.assertEqual(act(self.work, "verify", "V2")["state"], "confirmed")
        self.counts(1, 1, 1)

    def test_c16_receiver_error_does_not_restore_spent_permission(self):
        self.approve()
        with patch("briefing.delivery._receive", side_effect=OSError("interrupted")):
            sent = act(self.work, "send", "E1", version=1)
        self.assertEqual(sent["outcome"], "delivery_unknown")
        act(self.work, "send", "E2", version=1)
        self.assertEqual(status(self.work)["state"], "pending")
        self.counts(0, 0, 0)
