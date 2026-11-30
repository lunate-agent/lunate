## Why

`#860`'s first 50-instance run (`fifty-instance-off-baseline`) reported its baseline arm as
`resolved: 0, total: 1, spendUsd: null` and exited 0: the arm attempted one instance and stopped,
nothing compared that attempt count with the 50-instance sample, and the summary read as if the run
had produced a comparison. The per-instance official report that mini-swe-agent writes for one
invocation carries `total_instances: 1`, so a count taken from a single report can never be an arm's
count, and a run where one arm is short of the sample must not be green.

## What Changes

- `baseline_counts()` aggregates every per-instance `*.<run-id>.json` the baseline arm wrote, by the
  arm's own `baseline-<arm>` prefix, instead of reading the latest file alone. The arm's counted
  total is the number of instances it attempted — one summary row per attempt — never the
  `dataset_instances` of one per-instance report.
- Every arm row records its `attempted` count and the run's `sampleSize`, and is marked `failed` with
  a `shortfall` when it attempted fewer instances than the sample.
- The runner exits 1 (not 0) when any arm in the invocation is short of its sample, and
  `summary.json` records the run as `failed` with the short arms; `summary.md` carries an arm
  `Status` column naming the attempted/sample counts and a line naming the failed arms.
- A complete run (every arm attempted every selected instance) still exits 0. The sample is the
  selected subset, so a deliberate `--limit` smoke run is complete when every arm attempts every
  selected instance.
- `eval/README.md` documents the arm-attempted count and the short-sample failure.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the summary's arm count is the arm's own attempted count aggregated across
  instances, and a run where any arm attempted fewer instances than the sample exits nonzero and is
  recorded as failed instead of as a complete comparison.

## Impact

- `scripts/eval/swebench_baseline.py` — the per-arm aggregated official counts.
- `scripts/eval/swebench_run_support.py` — the arm's attempted count, shortfall and rendered status.
- `scripts/eval/swebench_run.py` — the failed-arm marking in the arm and merged summaries and the
  runner's exit code.
- `tests/scripts/test_swebench_run.py` — an aggregate-count test and a short-sample failure test.
- `eval/README.md`.
- No product (C#) code, no public API, no new NuGet package, no session-format change. Docker and
  live credentials stay on the run host; the harness change is exercised with fake runners.
