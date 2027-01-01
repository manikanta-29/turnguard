# TG-01 · Appointment confirmed after transfer

**Severity** High in the simulated workflow. An unexpected booking persists even though the caller requested a person. No external appointment system is connected.

## Reproduction

Run `python evaluate.py`, then `python dashboard.py`. Open the report and expand **Late after transfer**. Compare the [captured event sequence](example.json).

| Step | Input | Baseline | Guarded |
| --- | --- | --- | --- |
| 1 | Caller requests 09:00 | Lookup starts | Lookup starts |
| 2 | Caller requests reception | Handoff | Handoff |
| 3 | Availability returns for the old request | Confirms and stores 09:00 | Ignores callback, no stored visit |

## Root cause

The staff flag blocked new caller commands, but the callback path looked up the pending request independently. A UI that only checked the handoff response at step 2 would miss the later write.

The guarded session clears pending lookups when control changes. A timeout invalidates only its own request. A duplicate turn with the same ID cannot open another lookup. Each WebSocket owns a separate database and request map.

## Verification

- Replay all six orderings of timeout, handoff and callback. A confirmation that completed before transfer remains valid in this test policy.
- Catch an unexpected write even when a later step removes it.
- Reject a confirmation without a corresponding new visit.
- Send an identical callback ID down a second connection and verify that no data crosses sessions.

## Remaining risk

A real booking provider might already have committed a change before a cancellation reaches it. Local invalidation cannot reverse a remote commit. A production design would need provider-side idempotency, reconciliation and a staff-visible exception queue. A useful follow-up test would drop the connection after the provider commits but before acknowledgement.
