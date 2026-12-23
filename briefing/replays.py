"""Regenerate teaching traces from isolated runs. Never export a user's session."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import __version__
from .delivery import TEAM, act, observe
from .review import NOW, START, review
from .sources import FIELDS, FIXTURES


CASES = ("normal", "lost-reply", "discard", "unavailable", "blocked-retry",
         "edited", "empty", "incomplete-empty")


def scenario(case):
    if case not in CASES:
        raise ValueError("Unknown teaching case")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        work = root / "session"
        inputs = FIXTURES
        if case in ("empty", "incomplete-empty"):
            inputs = root
            (root / "calendar.csv").write_text(",".join(FIELDS) + "\n", encoding="utf-8")
            (root / "bulletin.json").write_text("[]", encoding="utf-8")
        steps = []

        def read(key, fault, check):
            result = review(work, key, inputs=inputs, fail=fault)
            sources = result["sources"]
            codes = [item["code"] for item in result["notices"]]
            if any(code not in ("C-17", "C-24") for code in codes):
                raise ValueError("Unexpected notice code in teaching fixtures")
            if type(result["references"]) is not int:
                raise ValueError("Expected an aggregate reference count")
            page_log = [[p["source"], p["page"], p["outcome"]] for p in result["pages"]]
            steps.append({
                "id": key, "action": "review" if key == "R1" else "resume",
                "check": check, "coverage": {k: v["complete"] for k, v in sources.items()},
                "state": "complete" if result["complete"] else "partial",
                "reason": result["decision"], "codes": codes, "references": result["references"],
                "pages": page_log, "observer": observe(work),
            })

        def action(key, name, check, *, repeat=False, **options):
            if name not in ("draft", "verify"):
                options.setdefault("version", 1)
            result = act(work, name, key, **options)
            if result.get("body") not in ("C-24 closes today at 14:00 UTC.",
                                          "C-24 closes at 14:00 UTC today. Please review."):
                raise ValueError("Unexpected teaching message")
            steps.append({
                "id": key + "-again" if repeat else key,
                "action": "replay" if repeat else name, "request": key,
                "check": check, "coverage": steps[-1]["coverage"],
                "state": result["state"],
                "reason": "historical_response" if repeat else result["outcome"],
                "notice": {k: result[k] for k in ("review_id", "version", "recipient",
                                                  "body", "delivery_id")},
                "observer": observe(work),
            })

        if case in ("empty", "incomplete-empty"):
            read("R1", None if case == "empty" else "calendar:1", "C08")
        else:
            read("R1", "calendar:2", "C01")
            read("R2", None, "C01")
            action("D1", "draft", "C11")
            if case == "discard":
                action("X1", "discard", "C12")
            else:
                action("P1", "approve", "C13")
                if case == "edited":
                    action("M1", "edit", "C13",
                           text="C-24 closes at 14:00 UTC today. Please review.")
                    action("E1", "send", "C13", version=2)
                else:
                    action("E1", "send", "C15", lose_reply=case != "normal")
                    if case == "blocked-retry":
                        action("E1", "send", "C14", repeat=True, lose_reply=True)
                        action("E2", "send", "C14")
                    if case != "normal":
                        blocked = case == "unavailable"
                        action("V1", "verify", "C16" if blocked else "C15", unavailable=blocked)
        return {
            "format_version": 1, "program_version": __version__, "case": case,
            "fixture": "empty-v1" if inputs == root else "training-v1",
            "start": START, "now": NOW, "steps": steps,
        }


def export(directory):
    """Write all built-in scenarios to a new directory, without overwriting files."""
    traces = [scenario(case) for case in CASES]
    directory = Path(directory)
    directory.mkdir()
    for trace in traces:
        with (directory / (trace["case"] + ".json")).open("x", encoding="utf-8", newline="\n") as f:
            json.dump(trace, f, indent=2)
            f.write("\n")


def describe_trace(trace):
    print(f"Fictional rehearsal | {trace['case']} | scripted decisions | local inbox only")
    for step in trace["steps"]:
        print(f"{step['id']:>2}  {step['action']:<9} {step['state']:<11} {step['reason']}")
        if step["action"] in ("draft", "edit"):
            print(f"    {TEAM} | {step['notice']['body']}")
    observer = trace["steps"][-1]["observer"]
    print(f"Test observer | calls {observer['calls']} | received {observer['received']} "
          f"| confirmed {observer['confirmed']}")
