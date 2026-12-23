"""Two small, immutable exercise inputs. Only the requested page is validated."""

import csv
import io
import json
from datetime import datetime
from pathlib import Path


FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"
FILES = {"bulletin": "bulletin.json", "calendar": "calendar.csv"}
FIELDS = ("ref", "code", "title", "published", "deadline")


class PageError(Exception):
    """The source cannot certify this page. Its checkpoint must stay put."""


def timestamp(text):
    """Require one sortable, second-precision UTC representation."""
    value = datetime.fromisoformat(text)
    if len(text) != 20 or not text.endswith("Z") or value.isoformat() != text[:-1] + "+00:00":
        raise ValueError("Expected YYYY-MM-DDTHH:MM:SSZ")
    return value


def normalize(row, number):
    if not isinstance(row, dict) or set(row) != set(FIELDS):
        raise PageError(f"Row {number}: expected exactly five fields")
    clean = {}
    for key in FIELDS:
        value = row[key]
        if not isinstance(value, str) or not value.strip():
            raise PageError(f"Row {number}: missing or invalid {key}")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise PageError(f"Row {number}: invalid text in {key}") from None
        clean[key] = value.strip()
    for key in ("published", "deadline"):
        try:
            timestamp(clean[key])
        except ValueError:
            raise PageError(f"Row {number}: invalid {key} (expected UTC)") from None
    return clean


def _unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        # Keep the error on its own row, even when it occurs on a later page.
        return None
    return dict(pairs)


def decode(source, raw):
    """Parse file structure once. Row-level errors belong to individual pages."""
    try:
        text = raw.decode("utf-8-sig")
        if source == "bulletin":
            rows = json.loads(text, object_pairs_hook=_unique_fields)
            if not isinstance(rows, list):
                raise PageError("Expected a JSON array")
            return rows
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        if tuple(next(reader, [])) != FIELDS:
            raise PageError("Missing or invalid calendar header")
        return [dict(zip(FIELDS, row)) if len(row) == len(FIELDS) else None
                for row in reader]
    except UnicodeDecodeError:
        raise PageError("Input must be UTF-8") from None
    except json.JSONDecodeError as error:
        raise PageError(f"Invalid JSON at line {error.lineno}") from None
    except csv.Error:
        raise PageError(f"Invalid CSV near line {reader.line_num}") from None


def read_page(rows, page, size):
    offset = (page - 1) * size
    batch = rows[offset:offset + size]
    return batch, offset + len(batch) >= len(rows)
