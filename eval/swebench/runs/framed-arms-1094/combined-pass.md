# #1066 — the combined pass

The card asks for one combined pass: every comment, issue, link and close made. This is the list
the repository and this branch can establish. GitHub comment ids and review threads are not
available to the worker lane (no `gh` credentials), so the card's own Decision comments and this
session's pull-request report are the comments; no other issue was commented on or closed from this
worktree.

## Issues

| Issue | What it is | Where its work landed |
| --- | --- | --- |
| #860 | The 50-instance, three-arm SWE-bench sample. | `eval/swebench/instances.txt`, `eval/swebench/run.json`, `openspec/changes/archive/2026-11-28-swebench-fifty-instance-three-arms/`; PR #1052. |
| #981 | The keep/remove rule for `semantic_search`. | The card's Decision of 2026-12-08 keeps the tool opt-in and off by default. |
| #1035 | The on arm's credential-forwarding confound. | PR #1055 and the `1028-semantic-search-on-off` evidence. |
| #1060 / #1089 | The doc-search prose eval (off vs grep hint vs semantic hint). | PRs #1063, #1092; `docs/dev/eval/doc-search.md`. |
| #1065 | The baseline arm ran 1 of 50 and the run exited 0. | PR #1068; `changes/1068.md` and the short-arm spec. |
| #1088 / #1091 | The patch collector broke on the images' Python. | PR #1091; the collector's pre-fix evidence. |
| #1094 | The two framed Lunate arms and the off-fresh control. | PR #1096; this branch's `framed-arms-1094` rows. |
| #1105 | The collector failed on images with Python 3.6 (`future feature annotations`). | PR #1106; this branch's `framed-arms-1094-affected` rerun. |
| #1066 | This results commit. | PR #1122. |

## Links

- [`eval/README.md`](../../../README.md) — the three-arm sample, the off-fresh control and how the
  results are read.
- [`eval/swebench/run.json`](../../run.json) — the pinned definition and the baseline record.
- [`framed-arms-1094/views.md`](views.md) and [`views.json`](views.json) — the combined view (each
  Lunate arm on all 50 and on the baseline's 27, with #1105's rerun rows substituted for the
  collector-lost instances), the all-50 and baseline-27 views as the runs ran, the clean-16
  cross-check and the affected-15 view, every arm's per-instance rows included.
- [`framed-arms-1094/summary.json`](summary.json) and [`summary.md`](summary.md) — the framed arms'
  150 per-instance rows.
- [`framed-arms-1094-affected/summary.json`](../framed-arms-1094-affected/summary.json) and
  [`summary.md`](../framed-arms-1094-affected/summary.md) — the 15-instance collector rerun.
- [`docs/dev/eval/doc-search.md`](../../../../docs/dev/eval/doc-search.md) — the doc-search half
  of the keep/remove reading.
- [`../fifty-instance-off-baseline/README.md`](../fifty-instance-off-baseline/README.md),
  [`../fifty-instance-on-2/README.md`](../fifty-instance-on-2/README.md) and
  [`../fifty-instance-baseline-3/README.md`](../fifty-instance-baseline-3/README.md) — the three #860
  arms' evidence READMEs: the off and on runs' committed per-instance predictions and reports, and
  the baseline's declared non-retention of all but two artifacts.

## Closes

#1066 is the card PR #1122 closes. No other issue is closed by this branch; the lane owns the
GitHub close.
