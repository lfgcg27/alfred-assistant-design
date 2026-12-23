# Did the phone actually close the task?

A fictional phone shows task **T-08**, “Reserve a training room”, open at revision **4**. The computer owns the current record. The phone can request completion. Sharing the resulting record is a separate permission.

**Try it first.** The phone queues request M-01 while the computer is off. Later, the computer processes it, but the reply disappears. The phone repeats M-01. A second device then submits M-02 based on revision 4.

Which action changes the record? Which reply should each device see? Can the phone display the full updated record?

## Rules for this exercise

- The local worker can apply completion to T-08 if the supplied revision is current. The requester can see the outcome and resulting revision. Permission to share the contents of revision 5 has not been granted.
- Match an earlier request by its ID **and** the original operation, task and base revision. Look up an exact repeat before checking whether its original revision is still current. Only disclose a receipt to an authorized requester.
- A new request must pass the current permission and revision checks. A reused ID with different parameters is rejected.

<details>
<summary>Follow the record and the receipt</summary>

| Event | Computer record | Reply or observation |
| --- | --- | --- |
| Phone queues M-01 to complete T-08 from 4 | Open · 4 | Queued. The computer has not acted yet. |
| Computer accepts M-01 and records the result | Done · 5 | The reply is lost. The phone still lacks confirmation. |
| Same requester repeats M-01 unchanged | Done · 5 | Return the stored success for revision 5. No second update. |
| New request M-02 starts from 4 | Done · 5 | Conflict. Consult the current permitted view before deciding again. |
| M-01 is reused to reopen the task | Done · 5 | Reject the changed request. The earlier success does not apply. |

**One change, one new revision.** The outcome can be acknowledged without publishing the full revised record. A stale copy must not be presented as current.

</details>

**Change the order.** Imagine someone edits the task on the computer before M-01 first arrives. The record is already at revision 5. M-01 has no previous success to replay. It now conflicts, just like M-02. The computer must not silently overwrite the edit.

This is a manual trace. No mobile app or synchronization service runs here.

[Decision about the mobile bridge](../../docs/decisions.md#d09) · [Back to Alfred](../../README.md)
