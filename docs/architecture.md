[Alfred](../README.md) / Architecture

# How a request moves through Alfred

The original system has three entry points. A chat session interprets a request, a scheduler wakes a local worker, or a phone deposits a request for the computer to handle. They share rules about scope and evidence. Each entry point has its own execution path.

![The four example paths through Alfred](architecture.svg)

## 1. Conversation

The host provides the model and available tools. Standing instructions describe responsibilities and limits. A local index points to the relevant policy, skill or record. The assistant selects the context for the task and checks what the current session permits. There is no assumption that a fixed router always picks the right procedure.

**Compare two offers.** The current quotes contain all the necessary facts. The coordinator can calculate the cost directly. In the [delegated version](../examples/offers/README.md), two reviewers receive different evidence. One calculates the first payment. The other checks a required feature. The coordinator checks identifiers, revisions and clauses before joining the results. A reviewer’s recommendation cannot authorize a purchase.

**Resume a lesson.** The [practice record](../examples/practice/learner-card.md) supplies a confirmed exercise, an unresolved attempt and a plan. The learner asks for a hint. The assistant uses the open attempt and waits. The next useful input is the learner’s reply, so a second reviewer adds little.

### Three ways to do work

| Mechanism | What it contributes | What it cannot establish by itself |
| --- | --- | --- |
| Skill | Reusable instructions for a specific kind of task | Whether an operation succeeded |
| Subagent | A scoped analysis returned to the coordinating session | Extra permission or a final decision |
| Tool or program | A concrete operation with observable output | Whether the person authorized a different action |

The original design groups eight local procedures into four pairs. These describe the responsibilities of the wider system. The two example skills in this edition are new, smaller teaching examples.

| Procedures | A decision they support |
| --- | --- |
| Memory and projects | Is this a lasting fact, an open task or just a suggestion? |
| Monitoring and reporting | What changed and which sources are missing? |
| Delegation and improvement | Would an independent check help, and who reviews the proposed change? |
| Maintenance and administration | What is safe to change and how could the previous state be restored? |

The coordinator can handle a request directly or assign bounded work. The original profiles cover extraction, comparison and critical review. The design allows up to three concurrent helpers with one level of delegation. Profile names alone cannot prove which model ran, how long it took or what it cost.

## 2. Scheduled work

A trigger starts a local process. A procedure definition describes timing and prerequisites. The worker checks whether the procedure is enabled, whether the particular action is permitted and where the previous attempt stopped. It reads through adapters and stores progress in SQLite. An eligible task may use a model where judgment is needed.

The [deadline exercise](../examples/briefing/README.md) isolates the deterministic part of that path. Two sources share one item. A second page holds another deadline. When the review finds one eligible deadline, the coordinator can draft a notice. The local example requires explicit approval for that text and recipient. The original system also supports prior permissions with a defined scope.

### What if the recipient records the notice but the sender gets no reply?

The [delivery module](../briefing/delivery.py) uses three separate SQLite commits for a successful send.

1. The sender checks the exact approved values, consumes permission and records a pending delivery ID. Only the operation that obtained this reservation can call the local receiver.
2. The simulated receiver records the call and the unique inbox entry. A lost reply can leave the sender uncertain even after this commit.
3. The sender records confirmation only after matching the ID and the approved review, version, destination and body. A later lookup can supply the same evidence.

If the process stops between the first two commits, the inbox may have received nothing. The reservation still blocks a second call. The case stays unresolved for manual review. This policy trades automatic recovery for protection against blind retries. The local inbox is part of the exercise and provides a lookup that many real destinations may lack.

[Compare the traces](../examples/replays/README.md) · [Inspect the process interruption tests](../tests/test_delivery.py)

## 3. Requests from a phone

The phone can read a limited projection and submit an identified request. A separate local worker checks the request, the current revision and the permitted action. It returns an outcome. That processing step needs no model. Processing can wait for the computer, an authorized session and a connection.

The [mobile walkthrough](../examples/mobile/README.md) distinguishes a duplicate request from a fresh request based on stale information. Applying a change locally does not automatically authorize sharing the revised record.

## What persists

| Layer | Example | Reason for separation |
| --- | --- | --- |
| Authoritative knowledge | Current project note in Markdown | Someone can inspect and correct it in one place. |
| Working context | One exercise and the learner’s request | A short task need not expose an entire history. |
| Operational state | Page checkpoint, attempt or receipt in SQLite | A restart should preserve what the worker has done. |
| Shared view | A permitted revision on another device | A local update may remain private. |

A background queue can carry a proposed note. A conflicting note needs review before it becomes authoritative. Recovery of a write and quality of the information written are separate questions.

[Why these choices were made](decisions.md) · [Back to the exercises](../README.md)
