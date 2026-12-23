# Alfred · Personal assistant architecture

**How much of a personal assistant does a request actually need?**

A learner asks for one hint. A buyer wants two quotes checked. A coordinator needs to know whether a deadline notice arrived. Each task calls for different information, different tools and a different stopping point.

This portfolio edition explains a personal assistant built around Codex, local records and Python automation. **Briefing** is the part you can run here. It reviews fictional deadlines and handles a lost reply using Python and SQLite. The other three requests are illustrated walkthroughs. The examples use fictional data throughout.

[Interactive demo](https://lfgcg27.github.io/en/#proyecto/alfred) · [Lost reply exercise](https://lfgcg27.github.io/en/#proyecto/alfred/aviso/lost-reply/E1) · [Explore the architecture](docs/architecture.md) · [Read 14 design decisions](docs/decisions.md) · [Try the delivery exercise](examples/briefing/README.md)

Use fictional inputs only. A manual run stores a copy of the inputs and their local path in SQLite. Keep working folders and terminal logs private. The scenarios below use temporary storage.

## Try a lost reply

Open a terminal in the folder containing this README. Run `python --version` and check for **Python 3.12**. On Windows, if you have the Python launcher, you can replace `python` with `py -3.12` in every command. With Python installed, the exercise works offline using only the standard library.

```sh
python -m briefing scenario lost-reply
```

A calendar read stops one page early. The next attempt finds a deadline that closes at 14:00 UTC. The exercise scripts approval of the draft, then simulates a lost reply from the inbox. Look for these two lines.

```text
E1  send      pending     reply_lost
V1  verify    confirmed   confirmed
```

The sender checks the original receipt. The final observer counts show **one call, one inbox entry and one confirmation**. Only the test observer can see all three directly.

## What if the lookup also fails?

```sh
python -m briefing scenario unavailable
python -m briefing demo
python -m unittest discover -s tests
```

- **Unavailable inbox.** The observer sees one call and one entry, but zero confirmations. The sender leaves delivery pending. Retrying blindly could duplicate the notice.
- **Reading demo.** The first attempt has two references to one notice. The next processes only calendar page 2 and identifies C-24 as the sole candidate. This command stops before drafting.
- **Tests.** Expect `OK`. The suite interrupts disposable child processes to check recovery and regenerates all [eight recorded scenarios](examples/replays/README.md).

A process could also stop **after reserving the send but before reaching the inbox**. In that case the sender is still unsure, yet there may be zero entries. [The delivery tests](tests/test_delivery.py) cover both outcomes. This design can leave a case for manual review. It cannot guarantee delivery through a real service.

## Four requests through Alfred

[![Four paths through Alfred, from request to checks and outcome](docs/architecture.svg)](docs/architecture.svg)

[Read the diagram as text](docs/architecture.md)

| Request | What to try |
| --- | --- |
| [Compare two offers](examples/offers/README.md) | Check the first payment and the export clause independently. Match the quote versions before making a recommendation. |
| [Resume a Python exercise](examples/practice/README.md) | Use the learner’s latest attempt to give one hint. What would change if you only had the lesson plan? |
| [Review deadlines](examples/briefing/README.md) | Recover a missing page, decide whether to approve the draft and inspect the receipt in SQLite. |
| [Close a task from a phone](examples/mobile/README.md) | Compare a repeated request with a new request based on an outdated version. |

### How the assistant divides the work

A **skill** is a reusable procedure. Try the [comparison guide](examples/skills/compare-offers/SKILL.md) or the [tutoring guide](examples/skills/resume-practice/SKILL.md) on paper. A **subagent** takes a bounded assignment. To rehearse delegation, give the [cost check](examples/offers/cost-review.md) and [feature check](examples/offers/feature-review.md) to separate readers. The coordinator checks the evidence and remains responsible for the recommendation.

This edition does not install the original assistant, read personal memory, start agents, sync devices or send messages outside the simulated inbox. The [manual exercise](examples/briefing/README.md) assumes one local writer and uses scripted or explicit approvals without user authentication.

## Project roles

I set the scope for this edition. I wanted people to see how the assistant adapts to a request, where human approval matters and how failures shaped the design. I chose to keep the portfolio separate from the personal system and to use fictional examples.

I used AI assistance to develop the Python implementation, create the examples and documentation, write tests and run checks. The commands above let you inspect the results independently. The [design notes](docs/decisions.md) identify observations from the original system separately from the exercises reproduced here.

## License

The code, documentation and fictional examples in this repository are available under the [MIT License](LICENSE). The personal assistant and its private records are outside this repository. This independent project is unaffiliated with the Alfred app for macOS.
