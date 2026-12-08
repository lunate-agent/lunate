# Run evidence — fifty-instance-baseline-3

This is the `baseline` arm of #860's 50-instance sample (`fifty-instance-baseline-3`), the
mini-swe-agent run after the baseline counted each per-instance report instead of only the latest
(PR #1068). It attempted 27 of the 50 instances; the card states it as 27 and never pads it to 50.
Its per-instance predictions, official reports and working tree stayed on the run host (the Strix
Halo box) and were not committed, so this directory names the missing evidence instead of
reconstructing it.

The records that survive are the aggregates in #1066's dated Decision of 2026-12-08:

| View | Instances | Resolved | Steps |
| --- | --- | --- | --- |
| The baseline's 27 | 27 attempted | 24 | 471 |
| Clean 16 | 16 | 14 | 263 |

The card's Acceptance records the 27-instance view as 18 resolved, while the Decision and
[`eval/README.md`](../../../README.md) record 24/27. Both are kept until the per-instance official
reports can settle the difference. The baseline records no spend, tokens or wall time in the
surviving records, and it has no `semantic_search` calls because it is mini-swe-agent.

The committed framed arms' rows on the same views are in
[`../framed-arms-1094/views.md`](../framed-arms-1094/views.md) and
[`../framed-arms-1094/views.json`](../framed-arms-1094/views.json).
