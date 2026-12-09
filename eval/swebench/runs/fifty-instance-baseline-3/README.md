# Run evidence — fifty-instance-baseline-3

The `baseline` arm of #860's sample: mini-swe-agent on the budget model, after the baseline counted
each per-instance report instead of only the latest (PR #1068). It attempted 27 of the 50 instances
and is never padded to 50. It ran under a $1.80 cap that the run reached; the reported spend is
unpriced because one row is unpriced, and its priced sum is $0.214433. The run's own rows are
[`summary.json`](summary.json): 27 rows, 24
resolved, 471 steps, 0 rows at the 50-step ceiling, 2388 s wall time. The rows settle the difference
the earlier stub recorded: the 27-instance view is **24/27**, not the 18 the card's Acceptance
carried.

## What is committed here

| Path | Contents |
| --- | --- |
| `summary.json` | The run's 27 per-instance rows: resolved, steps, spend, seconds, tokens, `hasPatch`, failure and `workDir`. Token counts are 0 because mini-swe-agent records no token usage; `semantic_search` is absent because mini-swe-agent has no Lunate tool. |
| `baseline/predictions.jsonl` | One line — `matplotlib__matplotlib-22719`'s empty prediction. Every other instance's prediction line was not retained. |
| `baseline/report.json` | One official `swebench.harness.run_evaluation` record — `django__django-17087`. Every other instance's report was not retained. |

## What is not retained

The committed tree holds only those two artifacts of the 27 instances' per-instance evidence. Of the
27 instances, 26 submitted a patch. The 26 other prediction lines and 25 of the 26 official reports
are not retained and are **not reconstructed** here. All 27 rows therefore record the same
`workDir`, `eval/swebench/runs/fifty-instance-baseline-3/baseline`, which holds exactly the two files
above; a reader can follow it to `django__django-17087`'s official verdict and the matplotlib
instance's empty prediction, and to nothing else. The 24/27 count is the run's own record in
`summary.json`, the same count the card's binding Decision of 2026-12-08 carries; it cannot be
re-derived from the committed artifacts for the 23 other resolved instances.

The per-instance rows are read in [`../framed-arms-1094/views.md`](../framed-arms-1094/views.md)
(all 50, the baseline's 27, the clean 16 and the combined views), beside the off and on arms.
