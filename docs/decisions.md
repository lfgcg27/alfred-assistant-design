[Alfred](../README.md) / Decisions

# Fourteen design decisions

These notes reconstruct decisions from a personal assistant with local automation. Historical observations describe bounded checks in the original environment. The links point to explanations or fictional exercises in this edition. They are separate from the underlying private records.

| Start with a question | Decisions |
| --- | --- |
| What changes between chat requests? | [Context](#d01) · [Records](#d02) · [Delegation](#d03) · [Teaching](#d04) |
| What can a background worker do? | [Separation](#d05) · [Permission](#d06) · [Checkpoints](#d07) · [Review](#d08) |
| What if a reply disappears? | [Mobile edits](#d09) · [Delivery](#d10) |
| How did failures change the design? | [Filtering](#d11) · [Metrics](#d12) · [Diagnosis](#d13) · [Scope](#d14) |

## D01

**Keep the entry instructions short**

A comparison of two quotes should not require loading a manual for mobile synchronization. Common rules live at the entry point. The assistant looks up procedures by task.

A procedure can be discoverable and still be missed. The original setup checked discovery separately from explicit use. The teaching examples make the selection visible.

[How context is selected](architecture.md)

## D02

**Keep one current record per fact**

A scheduled topic and a completed exercise can appear in the same history. An index leads to the current record, with evidence of what the person actually tried.

A background write can succeed while the note is wrong. In the example, removing the last attempt changes the right next question.

[Inspect the record](../examples/practice/learner-card.md)

## D03

**Delegate independent checks**

A price check and a clause review can proceed separately. The coordinator joins the evidence by identifier and revision. For two tiny quotes a direct check is often simpler.

Independent branches have been exercised in the original setup. Observing overlap does not establish a speedup or a saving. Try returning a clause from the wrong revision.

[Reconcile two reviews](../examples/offers/README.md)

## D04

**Change the mode of help**

A learner can ask for a hint today and a worked solution tomorrow. Change the teaching procedure and context while keeping the same underlying assistant.

The act of showing a solution supplies no evidence of independent mastery. Try both requests against the same card.

[Change the request](../examples/practice/README.md)

## D05

**Separate technical history from personal records**

Version the design and selected technical components separately from personal records and operational state. Prepare the teaching edition from new files and fictional inputs.

A file exclusion rule cannot redact text inside an allowed file. Review content and history before release. A successful selective restore in the original system only covered its selected files.

[What persists](architecture.md)

## D06

**Distinguish capability, activation and permission**

The presence of a publishing adapter establishes capability. The local worker also checks whether the procedure is enabled and whether its intended effect is allowed.

A request to prepare a notice can stop at a draft. Changing the recipient can change the authorization needed.

[Check the proposed effect](../examples/briefing/README.md)

## D07

**Keep progress per source**

The bulletin may finish while the calendar fails halfway. Preserve the completed work and resume the missing page using the same snapshot.

A cursor based on position is unreliable if the rows move. The local exercise rejects changed input bytes on resumption. Replaying a closed request returns the original response.

[Recover a missing page](../examples/briefing/README.md)

## D08

**Separate review from permission to change**

A reviewer can identify a design flaw without permission to edit the system. Keep the recommendation, permission to share it and authority to apply it separate.

The original design included supervised review trials. A complete recurring audit still required further validation at the design checkpoint. A trial alone cannot establish routine operation.

[Responsibilities of each role](architecture.md)

## D09

**Make the computer authoritative for mobile edits**

Two editable copies can diverge. The mobile side submits an identified request against a known revision. The computer checks it and returns the outcome.

A repeated request was handled without a second change in an original system trial. Processing can still wait for an available computer. A separate permission controls what is shared again.

[Replay a request](../examples/mobile/README.md)

## D10

**Check what happened after a lost reply**

A timeout can hide a completed action. With a queryable recipient, look up the delivery reference and compare the approved content before considering another send.

The original delivery tests exercised recovery. A recipient without a reliable lookup may leave the decision unresolved. The [unavailable inbox trace](../examples/replays/unavailable.json) keeps that uncertainty visible.

[Compare calls and receipts](../examples/briefing/README.md)

## D11

**Keep one bad entry from blocking a report**

An internal identifier triggered a filter intended for prose. The correction separated validated metadata from text, kept the text filter and marked rejected items as missing from coverage.

A subsequent report had a recorded receipt. That observation does not guarantee every later report succeeded. If every item is rejected, a useful outcome is a partial status without an empty publication.

[Scheduled reporting](architecture.md)

## D12

**Measure the service the user experiences**

Frequent successful checks can dominate a global success ratio. Group attempts by purpose and show incomplete coverage separately.

Illustrative arithmetic only. Ninety successful polls and five successful reports out of ten give 95 successes in 100 attempts. The report success rate is 50%. Neither measure is uptime.

[Distinguish incomplete and empty](../examples/briefing/README.md)

## D13

**Fix a symptom without overstating recovery**

Brief terminal windows appeared during background work. The original maintenance change suppressed windows for the affected calls and preserved more useful error information.

A monitored retry showed no new windows. It did not establish the parent of every earlier window or demonstrate recovery of the entire system. The check covered one symptom.

[Operational boundaries](architecture.md)

## D14

**Build a bounded teaching edition**

Even a simulation in the source system could reach private settings through imports. Recreate the important decisions with new data, portable guides and separate examples.

Briefing runs its reading stage against two local fixtures. A simulated recipient stores notices in a separate transaction. The [reading tests](../tests/test_review.py) and [delivery tests](../tests/test_delivery.py) include abrupt process exits on both sides of important commits.

[Current scope](../README.md)

[Back to Alfred](../README.md)
