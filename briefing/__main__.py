"""Run with python -m briefing demo from the repository root."""

import argparse
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from .delivery import ACTIONS, act, status
from .replays import CASES, describe_trace, export, scenario
from .review import NOW, START, review, show
from .sources import FIXTURES


LABELS = {
    "incomplete": "Review incomplete. Check the pending source.",
    "no_notices": "No new notices in the window.",
    "nothing_due_today": "Notices found. None close later today.",
    "review_required": "Manual review required. No single safe choice.",
    "ready_to_draft": "One deadline needs attention. Nothing sent.",
}


def describe(result):
    done = sum(s["complete"] for s in result["sources"].values())
    pages = ", ".join(f"{p['source']} {p['page']} ({p['outcome']})" for p in result["pages"])
    print(f"{result['request']} | {LABELS[result['decision']]}")
    print(f"  Pages in this attempt: {pages or 'none'}")
    count = len(result["notices"])
    print(f"  {done}/2 sources complete | {result['references']} references | "
          f"{count} unique {'notice' if count == 1 else 'notices'}")
    for name, state in result["sources"].items():
        if not state["complete"]:
            print(f"  Pending: {name} page {state['next_page']} - {state['error']}")
    for notice in result["notices"]:
        code = notice["code"]
        versions = {}
        for row in notice["evidence"]:
            label = f"{row['source']}/{row['ref']}"
            versions.setdefault((row["title"], row["deadline"]), []).append(label)
        mark = " [conflict]" if code in result["conflicts"] else ""
        for (title, deadline), refs in versions.items():
            print(f"  {code}{mark} | {title} | closes {deadline} | {', '.join(refs)}")
    if result["candidate"]:
        print(f"  Candidate for a draft: {result['candidate']}")


def demo():
    with TemporaryDirectory() as tmp:
        work = Path(tmp) / "review"
        first = review(work, "R1", fail="calendar:2")
        second = review(work, "R2")
        history = show(work, "R1")
        if first != history:
            raise RuntimeError("The original review changed on replay")
        return [first, second]


def main():
    parser = argparse.ArgumentParser(description="Review fictional course deadlines locally.")
    commands = parser.add_subparsers(dest="action", required=True)
    demo_cmd = commands.add_parser("demo", help="Run both attempts in temporary storage")
    read_cmd = commands.add_parser("review", help="Create a review or resume it by request ID")
    show_cmd = commands.add_parser("show", help="Look up an earlier result without reading inputs")
    for command in (demo_cmd, read_cmd, show_cmd):
        command.add_argument("--json", action="store_true", help="Print structured results")
    for command in (read_cmd, show_cmd):
        command.add_argument("directory", type=Path, help="Dedicated review folder")
        command.add_argument("request", help="Unique attempt ID, for example R1")
    read_cmd.add_argument("--inputs", type=Path, default=FIXTURES)
    read_cmd.add_argument("--page-size", type=int, default=1)
    read_cmd.add_argument("--start", default=START)
    read_cmd.add_argument("--now", default=NOW)
    read_cmd.add_argument("--fail", metavar="SOURCE:PAGE", help="Simulate an interruption")
    notice = commands.add_parser("notice", help="Decide on one local inbox notice")
    notice.add_argument("directory", type=Path)
    notice.add_argument("operation", choices=ACTIONS)
    notice.add_argument("request", help="Fresh operation ID, repeat it only for a replay")
    notice.add_argument("--version", type=int, help="Displayed draft version")
    notice.add_argument("--text", help="Replacement body for edit")
    notice.add_argument("--lose-reply", action="store_true", help="Hide the send receipt")
    notice.add_argument("--unavailable", action="store_true", help="Simulate a failed lookup")
    current = commands.add_parser("status", help="Read current sender state")
    current.add_argument("directory", type=Path)
    play = commands.add_parser("scenario", help="Run a scripted local scenario")
    play.add_argument("case", choices=CASES)
    for command in (notice, current, play):
        command.add_argument("--json", action="store_true")
    write = commands.add_parser("export", help="Export teaching cases to a new folder")
    write.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "export":
            export(args.directory)
            print(f"Wrote {len(CASES)} fictional scenarios.")
            return
        if args.action == "scenario":
            trace = scenario(args.case)
            if args.json:
                print(json.dumps(trace, indent=2))
            else:
                describe_trace(trace)
            return
        if args.action in ("notice", "status"):
            if args.action == "notice":
                result = act(args.directory, args.operation, args.request, version=args.version,
                             text=args.text, lose_reply=args.lose_reply, unavailable=args.unavailable)
            else:
                result = status(args.directory)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                print("Local simulation |", result["state"])
                if "request" in result:
                    print(f"Saved response for {result['request']} | {result['outcome']}")
                if "body" in result:
                    print(f"Review {result['review_id']} | version {result['version']}")
                    print(f"To: {result['recipient']} | {result['body']}")
                if result["state"] == "pending":
                    print("Check the receipt with verify. Resending is blocked.")
            return
        if args.action == "demo":
            results = demo()
        elif args.action == "show":
            results = [show(args.directory, args.request)]
        else:
            results = [review(args.directory, args.request, inputs=args.inputs,
                              page_size=args.page_size, start=args.start, now=args.now,
                              fail=args.fail)]
    except (ValueError, sqlite3.Error, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(results if args.action == "demo" else results[0], indent=2))
    else:
        if args.action == "demo":
            print("Fictional review | 15 April 2030, 10:00 UTC | no messages sent")
        for result in results:
            print()
            if args.action == "show":
                print("Historical response")
            elif args.action == "review":
                print("Saved result for this request ID. Use a new ID to advance.")
            describe(result)


if __name__ == "__main__":
    main()
