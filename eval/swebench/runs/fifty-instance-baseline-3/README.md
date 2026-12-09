# Run evidence — fifty-instance-baseline-3

The `baseline` arm of #860's sample: mini-swe-agent on the budget model, after the baseline counted each
per-instance report instead of only the latest (PR #1068). It attempted 27 of the 50 instances and is never padded to
50. The per-instance evidence is committed here — `baseline/baseline-<instance>.predictions.jsonl` and, where the
instance was scored, `report.json` — and the run's own rows are `summary.json`.

Committed rows: 27 attempted, 24 resolved,
471 steps, 0 limit hits. The rows
settle the difference the earlier stub recorded: the 27-instance view is **24/27**, not the
18 the card's Acceptance carried. One instance (a matplotlib image) has no prediction and counts as unresolved.
