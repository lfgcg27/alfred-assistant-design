"""Read coverage and the decision about a deadline are independent."""

from datetime import timedelta

from .sources import timestamp


def assess(evidence, complete, now):
    """Group all in-window observations, keeping disagreements visible."""
    grouped = {}
    for item in evidence:
        grouped.setdefault(item["code"], []).append(item)

    tomorrow = (timestamp(now).date() + timedelta(days=1)).isoformat() + "T00:00:00Z"
    notices = []
    due = []
    conflicts = []
    for code, rows in sorted(grouped.items()):
        versions = {(row["title"], row["deadline"]) for row in rows}
        if len(versions) > 1:
            conflicts.append(code)
        elif now < rows[0]["deadline"] < tomorrow:
            due.append(code)
        notices.append({"code": code, "evidence": rows})

    if not complete:
        decision = "incomplete"
    elif conflicts or len(due) > 1:
        decision = "review_required"
    elif not notices:
        decision = "no_notices"
    elif not due:
        decision = "nothing_due_today"
    else:
        decision = "ready_to_draft"

    return {
        "decision": decision,
        "references": len(evidence),
        "notices": notices,
        "conflicts": conflicts,
        "due_today": due,
        "candidate": due[0] if decision == "ready_to_draft" else None,
    }
