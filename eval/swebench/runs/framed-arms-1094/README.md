# Run evidence — framed-arms-1094

This directory holds the per-instance evidence of #1094's three framed arms on the 50-instance
sample, run on 2026-12-08 with the pinned definition in
[`eval/swebench/run.json`](../../run.json). The summary is the orchestrator's own
[`summary.json`](summary.json); [`summary.md`](summary.md) is its rendered form, and
[`views.json`](views.json) / [`views.md`](views.md) compose the all-50, baseline-27, clean-16 and
affected-15 views the card's Decision reads.

## Layout

| Path | Contents |
| --- | --- |
| `summary.json`, `summary.md` | The three framed arms' 150 rows, each with `workDir`, resolved, steps, spend, tokens, search calls and wall time. |
| `views.json`, `views.md` | The overlap views: the framed rows filtered to the 27 instances the baseline attempted and the 16 no Lunate arm lost to the collector defect, beside the aggregate baseline, off and on records, and the 15-instance collector rerun. |
| `<arm>/<instance>/predictions.jsonl` | The prediction line the official harness scored. |
| `<arm>/<instance>/report.json` | The official `swebench.harness.run_evaluation` report for a non-empty patch. |
| `<arm>/matplotlib__matplotlib-*/pull-failure.txt` | The nine never-started arm-instances: the image would not unpack on the host (`lchown … invalid argument`). |

Every `workDir` is repository-relative and resolves inside this directory. The nine matplotlib
arm-instances (three per arm) have no prediction and count as unresolved.

## What is not here

The baseline, off and on arms are separate runs on the Strix Halo box:
`fifty-instance-off-baseline`, `fifty-instance-on-2` and `fifty-instance-baseline-3`. Their
per-instance predictions, official reports, trajectories, steps, tokens, spend and wall time were
kept on that run host and are not in this repository. `views.json` records their aggregates from
the card's dated Decision and marks the per-instance rows as not retained; it does not reconstruct
them. The card's Acceptance records the baseline as 18 resolved, while the Decision's 27-instance
view and [`eval/README.md`](../../../README.md) record 24/27; both records are kept until the
missing per-instance reports can settle the difference.

The full-50 steps of the off and on arms and the baseline's spend are likewise not retained.
