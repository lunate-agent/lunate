## Why

An eval run's numbers are quoted as evidence for a build, but nothing in the run's own evidence says
which build produced them: a run tree records the model, the prompt, the tools and the spend, and a
reader has to take the binary on trust. #1153 tried to close that gap and was reverted in `335b3700`
because the record belonged in its own change, not in the tolerant-edit-matching card.

## What Changes

- The adapter's generated instance script probes the binary before the agent runs:
  `/opt/lunate/lunate --version` into `lunate-version.txt` in the instance's evidence directory, with
  the probe's failure ignored so it can never fail an instance.
- The adapter records the first line of that file as the instance's `lunateVersion` in the run's
  `run.json`, and leaves the record absent (`null`) when the binary printed nothing.
- The orchestrator records the head the run expected — `--expect-head <commit>` when given, else the
  checkout's own `HEAD` at the start of a spending pass — in its per-arm run file and in the merged
  `summary.json`, so a run says what it meant to measure.
- The rendered `summary.md` prints the build each arm ran in a `Build` column: the recorded version
  string, flagged when it names another commit than the expected head, `absent` when no row recorded
  one, and a note per instance row for an arm whose rows disagree or recorded nothing.
- A build that does not match makes the report's flag, not the run's exit code: a run that ran a
  different binary still recorded real numbers, and the report is where that is read.

No change to `src/`, the official evaluation, or the scoring path: this is the eval harness's
evidence and report.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the instance evidence records the tool's build (`lunate-version.txt` and
  `run.json`'s `lunateVersion`), the run records the head it expected, and the summary reports each
  arm's build and flags one that is not that head or that recorded none.

## Impact

- `scripts/eval/swebench_execution.py` — the version probe in the generated instance script and the
  per-instance `lunateVersion` record.
- `scripts/eval/swebench_run_support.py` — the pure build record (version, commit, verdict) and the
  `Build` column in `render_markdown`.
- `scripts/eval/swebench_run.py` — the `--expect-head` option, the checkout `HEAD` default, the
  expected head in the per-arm run file and the merge, and the row's `lunateVersion`.
- `tests/scripts/swebench_adapter_support.py`, `tests/scripts/test_swebench_adapter.py`,
  `tests/scripts/test_swebench_run.py`, `tests/scripts/test_swebench_arms.py` — the fake container
  writes the probe's output, and the record, the report column, the mismatch flag and the absent
  record are asserted.
- Documentation: `eval/README.md` (the run tree table and the run/report sections), `changes/<pr>.md`.
- No public API change, no new package, no settings key, no ADR.
