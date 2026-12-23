# Can we close today’s review?

**Run with Python 3.12.** The bulletin, calendar and inbox are fictional. Start with `python -m briefing scenario lost-reply` to see the entire case with scripted approval, or follow the steps below to make each decision yourself.

It is 10:00 UTC on 15 April 2030. A training coordinator needs to know which calls for applications close today. Review notices published from 08:00 inclusive to 10:00 exclusive. A deadline needs attention if it falls after 10:00 and before the next UTC day.

## First decision

| Source | Published UTC | Notice | Closing time UTC |
| --- | --- | --- | --- |
| Bulletin · row B1 | 08:04 | C-17 · Introduction to design | 18 Apr at 16:00 |
| Calendar · page 1 | 08:10 | C-17 · Introduction to design | 18 Apr at 16:00 |
| Calendar · page 2 | Unknown | Read interrupted | Unknown |

The bulletin is complete. Both sources use the same catalog IDs. Can the coordinator tell the team that nothing closes today? What should be read again?

<details>
<summary>Recover the missing page</summary>

There are two references to one notice. Only one source is complete. “Nothing closes today” would exceed the available evidence.

The next attempt resumes at calendar page 2 on the same input snapshot. It reveals **C-24 · Data workshop**, published at 09:35 and closing at **14:00 UTC today**. Three references now describe two notices. Both sources are complete. C-24 is the only one requiring attention.

Repeating the original request ID returns its historical partial response. A new attempt on the same review advances the checkpoint. A changed input snapshot requires a fresh review.

</details>

## Reproduce the first decision

From the repository root, run `python -m briefing demo`. Add `--json` to see each reference, the request that found it, per-source coverage and page outcomes. The demo uses a temporary folder and checks that the original response remains unchanged after recovery.

To inspect the same SQLite database across separate processes, choose a **new folder name** below an existing directory. For example, from the repository root run these commands in order.

```sh
python -m briefing review sample-run R1 --fail calendar:2
python -m briefing review sample-run R2
python -m briefing show sample-run R1 --json
```

| Request | Pages processed | Evidence in the review | Outcome |
| --- | --- | --- | --- |
| R1 | Bulletin 1 and calendar 1 saved, calendar 2 blocked | 2 references, 1 notice | incomplete |
| R2 | Calendar 2 only | 3 references, 2 notices | ready_to_draft |
| Show R1 | No new processing | Original 2 references, 1 notice | incomplete |

The database is `sample-run/review.sqlite3`. Use the same ID and options to complete an abruptly interrupted request or retrieve its saved response. Use a new ID after a **reported** interruption to advance the review. The program refuses to start another request while the previous one still lacks a final response. A completed response can be inspected with `show` even if the input files are no longer available.

On the first run, the program prepares the database in a temporary folder next to the requested directory. It moves the database into place after saving the first request. If the process stops abruptly during setup, retry the same command. A leftover `.briefing-*` folder may contain local input data. Keep it private.

### What gets saved

- [Two readers](../../briefing/sources.py) handle a [JSON bulletin](../../fixtures/bulletin.json) and a [CSV calendar](../../fixtures/calendar.csv). The local simulation snapshots both small files in SQLite. A new attempt compares the input bytes with the snapshot, including order. It reads the local files for this check, even for a completed source. Only pending logical pages are processed again.
- [The review engine](../../briefing/review.py) commits the rows, next page and event together. If the process stops after the last page, the stored rows are enough to rebuild the summary. A malformed record rolls back its page. Broken file structure can prevent parsing the whole source. Both files must exist when starting a session.
- [The decision rules](../../briefing/decisions.py) use observations published inside the review window. Earlier rows stay in SQLite but do not participate in this window’s comparison. Matching codes retain both sources. Different titles or deadlines within the window require review, even with full coverage. Two eligible deadlines also require human selection.

After R2, open the existing sample database from the repository root. Run `python -m sqlite3 sample-run/review.sqlite3`, paste the query below, then type `.quit` on a separate line before continuing. The query counts distinct references for each notice across all stored pages. The supplied rows are all inside the review window.

```sql
SELECT code, COUNT(*) AS reference_count
FROM evidence
GROUP BY code
ORDER BY code;
```

Expect `('C-17', 2)` and `('C-24', 1)`. Inspect `events` ordered by `sequence` to see which pages belonged to R2.

### Try a variation

Copy the two fixture files to a separate directory and use `--inputs` with that directory. For two complete empty sources, use an empty JSON array and only the CSV header. Try again in another new review folder with `--fail calendar:1`. Both counts are zero, but only the first result can close the review.

Use `--page-size`, `--start` and `--now` to change the exercise. Use whole UTC seconds such as `2030-04-15T10:00:00Z`. Fractional seconds in the window settings prevent startup. A fractional timestamp in either source blocks that page. The start, clock, input folder and page size stay fixed for a review. For changed input files, start another folder. Keep the database local. It contains the supplied inputs and their folder location. Use one process at a time per review.

[Run the acceptance tests](../../tests/test_review.py) with `python -m unittest discover -s tests`. The crash checks stop only disposable child processes working on temporary data.

## Second decision · send once, then verify

The coordinator approves one specific notice for the simulated training team inbox. The sender invokes delivery and the reply disappears. Should it invoke delivery again?

<details>
<summary>Check what the recipient recorded</summary>

The simulated inbox already contains one matching notice. The sender can only confirm that by checking the delivery reference, approved version, destination and text. A blind resend could create a second effect.

| Stage | Calls to send | Inbox entries | Confirmations at sender |
| --- | ---: | ---: | ---: |
| Approved, before sending | 0 | 0 | 0 |
| Inbox accepted, reply lost | 1 | 1 | 0 |
| Matching receipt verified | 1 | 1 | 1 |

The table shows the test observer’s view. The sender must keep the outcome uncertain until it sees a matching receipt. If the check fails, the result stays pending. A single inbox row alone cannot prove there was just one call.

</details>

## Make the decision yourself

Continue with the completed `sample-run` review from the first decision. Open the draft and read the recipient, text, review and version.

```sh
python -m briefing notice sample-run draft D1
```

If you want to discard version 1, use `python -m briefing notice sample-run discard X1 --version 1` and stop here. A discarded notice stays closed. Use another review folder to try another path.

If you approve that exact draft, run the following. The second command simulates a lost reply **after** the local inbox has recorded the message.

```sh
python -m briefing notice sample-run approve P1 --version 1
python -m briefing notice sample-run send E1 --version 1 --lose-reply
python -m briefing status sample-run
```

At this point the sender knows only that delivery is pending. To inspect the database before verification, use the [SQLite checks](#inspect-delivery-in-sqlite) below. Check what happens if a fresh send is attempted, then look up the receipt.

```sh
python -m briefing notice sample-run send E2 --version 1
python -m briefing notice sample-run verify V1
python -m briefing status sample-run
```

E2 is blocked. V1 confirms a matching receipt. To simulate a failed lookup, add `--unavailable` to the first verification, then verify with V2. A missing, different or inaccessible receipt keeps the notice pending. Only verification remains available after reservation.

### Inspect delivery in SQLite

Use the same `sample-run` from the manual exercise. After sending E1 with a lost reply, pause before V1. Python 3.12 includes a SQLite shell. From the repository root, open the existing database.

```sh
python -m sqlite3 sample-run/review.sqlite3
```

Paste these queries into the shell. Use `.quit` to leave before running the verification command. Reopen the shell and repeat the queries after V1.

```sql
SELECT source, ref, request_id, code
FROM evidence WHERE code = 'C-24';

SELECT delivery_id, state, approval IS NULL AS permission_spent,
       (SELECT COUNT(*) FROM calls) AS calls_to_inbox,
       (SELECT COUNT(*) FROM inbox) AS stored_messages
FROM notice;
```

The first query returns `('calendar', 'A2', 'R2', 'C-24')`. Before verification, expect `('E1', 'pending', 1, 1, 1)`. After a successful V1, expect `('E1', 'confirmed', 1, 1, 1)`. Only the sender state changes. A blocked E2 leaves the counts unchanged.

The empty approval field is meaningful here because E1 has already reserved this delivery. A new draft also has no approval. The [send operation](../../briefing/delivery.py) records the reservation and clears the approval in the same transaction. The simulated inbox stores the message in a separate transaction.

### What changes the decision?

- Use `edit M1 --version 1 --text "Please review C-24 before the deadline."` or `revoke X1 --version 1` after the directory argument and before sending. Both return the notice to draft with a fresh version. Inspect it again before approving.
- The only permitted recipient is the fictional training team. An approval is tied to the latest completed reading request, draft version, recipient and exact text. When a new reading supersedes a draft or approval, `status` shows `stale_review`. Create a fresh draft and approve its new version. If delivery was already pending, verify the receipt instead.
- Every action has an operation ID. Repeating the same ID with identical parameters returns the saved response, even if a later decision has changed the current state. Use `status` for current state. A historical approval cannot restore a revoked permission.
- The approval rule is local to the exercise. There is no user authentication. Anyone with control of the exercise files can modify the database. Keep one process per review. Use fictional data only.

For a separate view of what actually reached the inbox, compare [eight recorded scenarios](../replays/README.md). Use `python -m briefing export fresh-traces` to regenerate the complete set from the built-in exercises. Git keeps these JSON files in LF format so that the byte comparison works on Windows too.

## Two more checks

- **Two empty results.** Two complete empty sources permit “no new notices”. One empty source and a failed calendar permit only “none found in the material checked”.
- **Changed message.** Approval covers the specific version and destination. Editing the message before sending requires a fresh decision. Discarding it results in zero calls.

[Reading checkpoints](../../docs/decisions.md#d07) · [Lost replies](../../docs/decisions.md#d10) · [Back to Alfred](../../README.md)
