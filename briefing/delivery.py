"""One supervised notice per local review. All effects stay in SQLite."""

import json
import sqlite3
from contextlib import closing

from .review import _open


TEAM = "Training team"
SCHEMA = """
CREATE TABLE IF NOT EXISTS notice (
    id INTEGER PRIMARY KEY CHECK(id=1),
    review_id TEXT NOT NULL REFERENCES requests(id),
    version INTEGER NOT NULL, recipient TEXT NOT NULL, body TEXT NOT NULL,
    state TEXT NOT NULL, approval TEXT, delivery_id TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS operations (
    request_id TEXT PRIMARY KEY, parameters TEXT NOT NULL, response TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS calls (delivery_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inbox (delivery_id TEXT PRIMARY KEY, payload TEXT NOT NULL);
"""


def _current(db):
    return db.execute("SELECT * FROM notice").fetchone()


def _latest(db):
    row = db.execute("SELECT response FROM requests ORDER BY rowid DESC LIMIT 1").fetchone()
    if not row or not row["response"]:
        raise ValueError("Finish the reading request first")
    return json.loads(row["response"])


def _payload(row):
    """The exact values the person approved, scoped to this review database."""
    return json.dumps([row[k] for k in ("review_id", "version", "recipient", "body")])


def _view(db, row):
    if not row:
        return {"state": "no_draft"}
    result = {k: row[k] for k in ("review_id", "version", "recipient", "body",
                                  "state", "delivery_id")}
    if row["state"] in ("draft", "approved"):
        latest = db.execute("SELECT id FROM requests ORDER BY rowid DESC LIMIT 1").fetchone()
        if latest["id"] != row["review_id"]:
            result["state"] = "stale_review"
    return result


def _record(db, request, parameters, outcome):
    result = {"request": request, "outcome": outcome, **_view(db, _current(db))}
    db.execute(
        """INSERT INTO operations VALUES (?, ?, ?)
           ON CONFLICT(request_id) DO UPDATE SET response=excluded.response""",
        (request, parameters, json.dumps(result)),
    )
    return result


def _draft(db, row):
    latest = _latest(db)
    if not latest["complete"] or latest["decision"] != "ready_to_draft":
        return "no_eligible_notice"
    if row and row["review_id"] == latest["request"]:
        return "draft_already_exists"
    code = latest["candidate"]
    notice = next(n for n in latest["notices"] if n["code"] == code)
    deadline = notice["evidence"][0]["deadline"][11:19].removesuffix(":00")
    body = f"{code} closes today at {deadline} UTC."
    db.execute(
        """INSERT INTO notice(id, review_id, version, recipient, body, state)
           VALUES(1, ?, 1, ?, ?, 'draft')
           ON CONFLICT(id) DO UPDATE SET review_id=excluded.review_id,
           version=version+1, body=excluded.body, recipient=excluded.recipient,
           state='draft', approval=NULL""", (latest["request"], TEAM, body),
    )
    return "draft_created"


def _prepare(db, row, action, version, text, request):
    """Validate a versioned action inside the sender transaction."""
    if row and row["state"] in ("pending", "confirmed", "discarded"):
        return "send_blocked" if action == "send" else "notice_locked"
    if action == "draft":
        return _draft(db, row)
    if not row or row["version"] != version:
        return "wrong_version"
    if row["review_id"] != _latest(db)["request"]:
        return "stale_review"
    if row["recipient"] != TEAM:
        return "destination_blocked"
    if action == "discard":
        db.execute("UPDATE notice SET state='discarded', approval=NULL")
        return "discarded"
    if action == "edit":
        db.execute("""UPDATE notice SET body=?, version=version+1,
                      state='draft', approval=NULL""", (text,))
        return "approval_required"
    if action == "revoke" and row["state"] == "approved":
        db.execute("UPDATE notice SET version=version+1, state='draft', approval=NULL")
        return "revoked"
    if action == "approve" and row["state"] == "draft":
        db.execute("UPDATE notice SET state='approved', approval=?", (_payload(row),))
        return "approved"
    if action == "send":
        reserved = db.execute(
            """UPDATE notice SET state='pending', approval=NULL, delivery_id=?
               WHERE state='approved' AND version=? AND approval=? AND delivery_id IS NULL""",
            (request, version, _payload(row)),
        ).rowcount
        return "reserved" if reserved == 1 else "send_blocked"
    return "invalid_transition"


def _receive(db, delivery_id, payload):
    """Simulated recipient. A call and a distinct inbox item are different facts."""
    with db:
        db.execute("INSERT INTO calls VALUES (?)", (delivery_id,))
        db.execute("INSERT OR IGNORE INTO inbox VALUES (?, ?)", (delivery_id, payload))
    return _lookup(db, delivery_id)


def _lookup(db, delivery_id):
    return db.execute("SELECT * FROM inbox WHERE delivery_id=?", (delivery_id,)).fetchone()


def _confirm(db, row, receipt):
    if receipt is None:
        return "receipt_missing"
    if (receipt["delivery_id"] != row["delivery_id"]
            or receipt["payload"] != _payload(row)):
        return "receipt_mismatch"
    db.execute("UPDATE notice SET state='confirmed' WHERE state='pending'")
    return "confirmed"


def _verify(db, row, unavailable):
    if not row or row["state"] != "pending":
        return "already_confirmed" if row and row["state"] == "confirmed" else "nothing_pending"
    if unavailable:
        return "inbox_unavailable"
    try:
        receipt = _lookup(db, row["delivery_id"])
    except (OSError, sqlite3.OperationalError):
        return "inbox_unavailable"
    return _confirm(db, row, receipt)


ACTIONS = ("draft", "edit", "approve", "revoke", "discard", "send", "verify")


def act(directory, action, request, *, version=None, text=None, lose_reply=False,
        unavailable=False):
    """Make one decision. Repeating an operation ID returns its historical result."""
    if action not in ACTIONS or not request.strip():
        raise ValueError("Expected a known action and a non-empty operation ID")
    if (action in ("draft", "verify") and version is not None
            or action not in ("draft", "verify") and (type(version) is not int or version < 1)):
        raise ValueError("Supply the displayed --version except for draft and verify")
    if action == "edit":
        if not text or not text.strip():
            raise ValueError("Editing requires non-empty --text")
    elif text is not None:
        raise ValueError("Only edit accepts --text")
    if (lose_reply and action != "send") or (unavailable and action != "verify"):
        raise ValueError("Use --lose-reply for send or --unavailable for verify")
    parameters = json.dumps([action, version, text, lose_reply, unavailable])

    with closing(_open(directory)) as db:
        if db.execute("SELECT 1 FROM requests WHERE id=?", (request,)).fetchone():
            raise ValueError("Request ID already used for reading")
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM operations WHERE request_id=?", (request,)).fetchone()
            if old:
                if old["parameters"] != parameters:
                    raise ValueError("Operation ID reused with different parameters")
                return json.loads(old["response"])
            row = _current(db)
            if action == "verify":
                outcome = _verify(db, row, unavailable)
            else:
                outcome = _prepare(db, row, action, version, text, request)
            result = _record(db, request, parameters, outcome)
            if outcome != "reserved":
                return result
            payload = _payload(row)

        # The permission is spent. A crash from here on permits lookup only.
        try:
            receipt = _receive(db, request, payload)
        except (OSError, sqlite3.OperationalError):
            with db:
                return _record(db, request, parameters, "delivery_unknown")
        with db:
            outcome = "reply_lost" if lose_reply else _confirm(db, _current(db), receipt)
            return _record(db, request, parameters, outcome)


def status(directory):
    """Sender view only. Looking at this view cannot confirm delivery."""
    with closing(_open(directory, readonly=True)) as db:
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='notice'")
        return _view(db, _current(db) if exists.fetchone() else None)


def observe(directory):
    """Test observer, deliberately separate from the sender's view."""
    with closing(_open(directory, readonly=True)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='calls'").fetchone():
            return {"calls": 0, "received": 0, "confirmed": 0}
        return dict(db.execute(
            """SELECT (SELECT count(*) FROM calls) AS calls,
                      (SELECT count(*) FROM inbox) AS received,
                      (SELECT count(*) FROM notice WHERE state='confirmed') AS confirmed"""
        ).fetchone())
