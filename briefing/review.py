"""One local SQLite database per review, one writer at a time."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .decisions import assess
from .sources import FILES, FIXTURES, PageError, decode, normalize, read_page, timestamp


START = "2030-04-15T08:00:00Z"
NOW = "2030-04-15T10:00:00Z"

SCHEMA = """
CREATE TABLE review (settings TEXT NOT NULL);
CREATE TABLE requests (
    id TEXT PRIMARY KEY, fault TEXT, response TEXT
);
CREATE TABLE sources (
    name TEXT PRIMARY KEY, snapshot BLOB NOT NULL,
    next_page INTEGER DEFAULT 1, done INTEGER DEFAULT 0,
    failed_on TEXT REFERENCES requests(id), error TEXT
);
CREATE TABLE evidence (
    source TEXT REFERENCES sources(name), ref TEXT, code TEXT, title TEXT,
    published TEXT, deadline TEXT, request_id TEXT REFERENCES requests(id),
    PRIMARY KEY (source, ref)
);
CREATE TABLE events (
    sequence INTEGER PRIMARY KEY, request_id TEXT REFERENCES requests(id),
    source TEXT, page INTEGER, outcome TEXT
);
"""


def _open(directory, create=False, *, readonly=False):
    file = Path(directory) / "review.sqlite3"
    if not create and not file.is_file():
        raise ValueError("No review in that directory")
    if create:
        file.parent.mkdir()
    mode = "rwc" if create else "rw"
    if readonly:
        mode = "ro"
    db = sqlite3.connect(file.resolve().as_uri() + "?mode=" + mode, uri=True)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def _snapshot(inputs):
    return {name: (inputs / filename).read_bytes() for name, filename in FILES.items()}


def _register(db, request, settings, fault, inputs, initial):
    """Return a finished response verbatim or reserve the active request."""
    if initial is not None:
        db.executescript("BEGIN;\n" + SCHEMA)
        db.execute("INSERT INTO review VALUES (?)", (settings,))
        for name, raw in initial.items():
            db.execute("INSERT INTO sources(name, snapshot) VALUES (?, ?)", (name, raw))
    else:
        current = db.execute("SELECT settings FROM review").fetchone()
        if not current or current[0] != settings:
            raise ValueError("Changed inputs, window or page size. Start a new review.")

    old = db.execute("SELECT * FROM requests WHERE id = ?", (request,)).fetchone()
    if old:
        if old["fault"] != fault:
            raise ValueError("Request ID reused with a different simulated failure")
        if old["response"] is not None:
            return old["response"]
        # A crash after the last page needs only the local summary.
        unread = db.execute(
            "SELECT 1 FROM sources WHERE done=0 AND failed_on IS NOT ?", (request,)
        ).fetchone()
        if not unread:
            return None

    pending = db.execute("SELECT id FROM requests WHERE response IS NULL").fetchone()
    if pending and not old:
        raise ValueError(f"Finish request {pending['id']} before opening another")
    if initial is None:
        saved = dict(db.execute("SELECT name, snapshot FROM sources"))
        if _snapshot(inputs) != saved:
            raise ValueError("Source contents changed. Start a new review.")
    if not old:
        has_actions = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='operations'"
        ).fetchone()
        if has_actions and db.execute(
                "SELECT 1 FROM operations WHERE request_id=?", (request,)).fetchone():
            raise ValueError("Request ID already used for a notice")
        db.execute("INSERT INTO requests(id, fault) VALUES (?, ?)", (request, fault))
    return None


def _store_row(db, source, request, row, number):
    item = normalize(row, number)
    old = db.execute(
        "SELECT ref, code, title, published, deadline FROM evidence WHERE source=? AND ref=?",
        (source, item["ref"]),
    ).fetchone()
    if old is not None:
        if dict(old) != item:
            raise PageError(f"Row {number}: reference {item['ref']} changed within source")
        return
    db.execute(
        """INSERT INTO evidence VALUES
           (:source, :ref, :code, :title, :published, :deadline, :request)""",
        dict(item, source=source, request=request),
    )


def _event(db, request, source, page, outcome):
    db.execute(
        "INSERT INTO events(request_id, source, page, outcome) VALUES (?,?,?,?)",
        (request, source, page, outcome),
    )


def _read_source(db, source, request, size, fault):
    state = db.execute("SELECT * FROM sources WHERE name=?", (source,)).fetchone()
    if state["done"] or state["failed_on"] == request:
        return
    page = state["next_page"]
    rows = None
    while True:
        try:
            if fault == f"{source}:{page}":
                raise PageError("Simulated interruption")
            if rows is None:
                rows = decode(source, state["snapshot"])
            batch, done = read_page(rows, page, size)
            with db:
                for number, row in enumerate(batch, (page - 1) * size + 1):
                    _store_row(db, source, request, row, number)
                db.execute(
                    """UPDATE sources SET next_page=?, done=?, failed_on=NULL, error=NULL
                       WHERE name=?""", (page + 1, done, source),
                )
                _event(db, request, source, page, "complete" if done else "saved")
        except PageError as exc:
            # The page transaction has rolled back. Record only the interruption.
            with db:
                db.execute("UPDATE sources SET failed_on=?, error=? WHERE name=?",
                           (request, str(exc), source))
                _event(db, request, source, page, "blocked")
            return
        if done:
            return
        page += 1


def _finish(db, request, start, now):
    sources = {}
    for row in db.execute("SELECT name, done, next_page, error FROM sources ORDER BY name"):
        sources[row["name"]] = {
            "complete": bool(row["done"]),
            "next_page": None if row["done"] else row["next_page"],
            "error": row["error"],
        }
    evidence = [dict(row) for row in db.execute(
        """SELECT source, ref, code, title, published, deadline, request_id
           FROM evidence WHERE published >= ? AND published < ?
           ORDER BY code, source, ref""", (start, now),
    )]
    complete = all(s["complete"] for s in sources.values())
    result = {
        "request": request, "start": start, "now": now,
        "complete": complete, "sources": sources,
        "pages": [dict(row) for row in db.execute(
            """SELECT source, page, outcome FROM events
               WHERE request_id=? AND source IS NOT NULL ORDER BY sequence""", (request,),
        )],
        **assess(evidence, complete, now),
    }
    with db:
        _event(db, request, None, None, result["decision"])
        db.execute("UPDATE requests SET response=? WHERE id=?", (json.dumps(result), request))
    return result


def review(directory, request, *, inputs=FIXTURES, page_size=1, start=START, now=NOW, fail=None):
    """Run or replay an attempt. A fresh request ID resumes an incomplete review."""
    if not request.strip() or type(page_size) is not int or page_size < 1:
        raise ValueError("A request ID and positive integer page size are required")
    if timestamp(start) >= timestamp(now):
        raise ValueError("The start must precede the review time")
    if fail is not None:
        name, _, page = fail.partition(":")
        if name not in FILES or not page.isdecimal() or int(page) < 1 or str(int(page)) != page:
            raise ValueError("Use a source and page such as calendar:2")
    inputs = Path(inputs).absolute()
    settings = json.dumps([str(inputs), start, now, page_size])
    directory = Path(directory).absolute()
    creating = not directory.exists()
    if creating:
        initial = _snapshot(inputs)
        with TemporaryDirectory(dir=directory.parent, prefix=".briefing-") as tmp:
            stage = Path(tmp) / "new"
            with closing(_open(stage, create=True)) as db, db:
                _register(db, request, settings, fail, inputs, initial)
            if directory.exists() or directory.parent.resolve() != stage.resolve().parents[1]:
                raise ValueError("Unexpected review destination")
            stage.rename(directory)
    with closing(_open(directory)) as db:
        if not creating:
            with db:
                saved = _register(db, request, settings, fail, inputs, None)
            if saved is not None:
                return json.loads(saved)
        for source in FILES:
            _read_source(db, source, request, page_size, fail)
        return _finish(db, request, start, now)


def show(directory, request):
    """Retrieve a historical result without consulting either input file."""
    with closing(_open(directory, readonly=True)) as db:
        row = db.execute("SELECT response FROM requests WHERE id=?", (request,)).fetchone()
        if row is None or row["response"] is None:
            raise ValueError("No completed response for that request")
        return json.loads(row["response"])
