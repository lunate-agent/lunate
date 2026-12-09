# Run evidence — framed-arms-1094

This directory holds the per-instance evidence of #1094's three framed arms on the 50-instance
sample, run on 2026-12-08 with the pinned definition in
[`eval/swebench/run.json`](../../run.json), under a $3.00 cap that was not reached ($2.159046
reported). The summary is the orchestrator's own
[`summary.json`](summary.json); [`summary.md`](summary.md) is its rendered form, and
[`views.json`](views.json) / [`views.md`](views.md) compose the combined, all-50, baseline-27,
clean-16 and affected-15 views the card reads from the committed rows of all five runs.

## Layout

| Path | Contents |
| --- | --- |
| `summary.json`, `summary.md` | The three framed arms' 150 rows, each with `workDir`, resolved, steps, spend, tokens, search calls and wall time. |
| `views.json`, `views.md` | The views over the three framed arms, the off and on arms and the baseline: combined (the headline), all-50, baseline-27, clean-16 and the 15-instance collector rerun. Every arm's per-instance rows are carried. |
| `<arm>/<instance>/predictions.jsonl` | The prediction line the official harness scored. |
| `<arm>/<instance>/report.json` | The official `swebench.harness.run_evaluation` report for a non-empty patch. |
| `<arm>/matplotlib__matplotlib-*/pull-failure.txt` | The nine never-started arm-instances: the image would not unpack on the host (`lchown … invalid argument`). |

Every `workDir` is repository-relative and resolves inside this directory. The nine matplotlib
arm-instances (three per arm) have no prediction and count as unresolved.

## The other four runs in the views

The off, on and baseline arms are separate runs on the Strix Halo box:
[`fifty-instance-off-baseline`](../fifty-instance-off-baseline/README.md),
[`fifty-instance-on-2`](../fifty-instance-on-2/README.md) and
[`fifty-instance-baseline-3`](../fifty-instance-baseline-3/README.md). Their per-instance rows are
committed in each run's `summary.json` and `views.json`/`views.md` compute from them — no aggregate
is copied from the card where a row can settle it. The off and on runs also commit their
per-instance predictions and official reports; the baseline's per-instance predictions and reports
were not retained and its README says which two artifacts survive.

The #1105 rerun, [`framed-arms-1094-affected`](../framed-arms-1094-affected/summary.json), supplies the
rows substituted for the instances the framed arms lost to the Python 3.6 collector defect. The
combined view is the headline: each Lunate arm on all 50 with those rows in place, and the same rows
on the baseline's 27 beside the baseline. The clean 16 and the run as it ran stay as cross-checks.
Limit hits are recomputed as `steps == 50`; the harness's per-row `limit` field is null in every row
and is not read.

The card's Acceptance records the baseline as 18 resolved, while the committed baseline rows and the
Decision's 27-instance view record 24/27; both records stay labelled in `views.md` until a rerun with
retained per-instance reports settles the difference.
