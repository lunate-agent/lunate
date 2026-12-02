## Why

The patch collector the adapter writes into every SWE-bench instance uses
`subprocess.CompletedProcess[bytes]` as a function annotation. That PEP 585 subscript is evaluated when
the function is defined on Python 3.8, so the collector raises
`TypeError: 'type' object is not subscriptable` before it reads the testbed, and the instance is
reported as `empty patch`. A harness bug then reads as a model result: on run
`fifty-instance-on-2` at least two of the six `empty patch` rows are this failure.

The same defect hides the failure from the run's row: the container script swallows the collector's
exit code, so neither `run.json` nor the committed summary can distinguish a broken collector from an
agent that produced no change.

## What Changes

- The collector defers its annotations with `from __future__ import annotations`, keeping its
  `subprocess.CompletedProcess[bytes]` form without evaluating it on Python 3.8.
- The container script writes the collector's exit code and output beside the patch, instead of
  swallowing them.
- The adapter records a collector failure as `collectorExitCode` and `collectorTraceback` plus a
  `failure` reason on the instance row, marks the instance as not completed, and submits an empty
  prediction instead of a partial or stale patch.
- The orchestrator carries the collector's failure reason and traceback into the committed summary
  row, taking precedence over `empty patch`.
- A test parses the collector as Python 3.8 syntax and requires its annotations to be deferred, so a
  future PEP 585 annotation is caught before a fifty-instance run; the CI gate also installs a Python
  3.8 and executes the collector with it, so the check is evidence of the image's interpreter rather
  than of the source's shape.
- `eval/README.md` documents the collector artifacts and the distinct failure.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the patch collector runs on the images' oldest Python (3.8), and a collector
  failure is recorded as itself with its traceback rather than as an empty patch.

## Impact

- `scripts/eval/swebench_execution.py` — the collector source, the container script and the instance
  row.
- `scripts/eval/swebench.py` — failed-instance reporting and predictions for a failed collector.
- `scripts/eval/swebench_run.py` — the committed summary row's failure reason.
- `tests/scripts/test_swebench_adapter.py`, `tests/scripts/test_swebench_adapter_preflight.py`,
  `tests/scripts/test_swebench_run.py` and the fake Docker fixture.
- `.github/workflows/ci.yml` — the `platform` job installs Python 3.8 and runs the collector's check
  with it.
- `eval/README.md`.
- No product (C#) code, no public API, no new NuGet package, no session-format change.
