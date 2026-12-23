[Alfred](../../README.md) / [Briefing](../briefing/README.md) / Recorded scenarios

# What happened to the notice?

Each JSON file is a complete, ordered run against a fresh local SQLite database. All decisions in these examples are scripted. To choose the exact text yourself, use the [manual commands](../briefing/README.md). Nothing is sent outside the database.

| Scenario | What changes | Send calls / inbox entries / sender confirmations |
| --- | --- | --- |
| [normal](normal.json) | The inbox replies immediately | 1 / 1 / 1 |
| [lost-reply](lost-reply.json) | The reply disappears. A lookup confirms delivery. | 1 / 1 / 1 |
| [blocked-retry](blocked-retry.json) | A double click replays the saved result. A fresh send is blocked. A lookup succeeds. | 1 / 1 / 1 |
| [unavailable](unavailable.json) | The inbox receives the notice but cannot answer a later lookup. | 1 / 1 / 0 |
| [discard](discard.json) | The coordinator declines the draft. | 0 / 0 / 0 |
| [edited](edited.json) | A text change invalidates approval. An attempt to use the new draft without fresh approval is blocked. | 0 / 0 / 0 |
| [empty](empty.json) | Both sources respond with no notices. | 0 / 0 / 0 |
| [incomplete-empty](incomplete-empty.json) | No notices are visible but a source is missing. | 0 / 0 / 0 |

## Read a trace

Start with `case`, `fixture`, `program_version`, `format_version` and the fixed UTC window. Steps are in array order. Each has an ID within that case, an action, source coverage, a state, a reason and a check reference. A notice includes its review ID, version, destination, exact text and delivery ID when reserved. An operation replay has its own step ID and reuses the original request key.

**Keep the observer separate.** A sender can say “pending” while an examiner with access to the inbox sees one entry. Use the sender state and reason to decide what action to offer. Reveal the observer counters only when explaining the evidence. Never infer success from an inbox counter in the sender view.

The [reading tests](../../tests/test_review.py) cover C01 for interrupted pages, C08 for empty results and C11 for selecting a single deadline. The [delivery tests](../../tests/test_delivery.py) cover C12 for discard, C13 for approval, C14 for duplicate calls, C15 for receipts and C16 for uncertainty. [Replay tests](../../tests/test_replays.py) check C17 and compare the common steps before branches diverge.

## Reproduce the files

From the repository root, use `python -m briefing scenario lost-reply --json` for one run or `python -m briefing export fresh-traces` for all eight. Choose a directory that does not exist. Export uses only the built-in scenarios and never accepts a path to a working database. The test suite regenerates the files and compares their bytes with the copies here.

These runs use the supplied fictional files. Keep them unchanged for reproducibility. Use the review command with a separate input directory for experiments. The traces demonstrate a local simulation with a queryable inbox. They cannot establish delivery guarantees for email or other external systems.
