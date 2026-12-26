## Why

An arm the host kills mid-run leaves no `exit-code` file and no patch, so the run records its
signal exit (for example `exitCode: 137`, 128 + SIGKILL) as an ordinary unresolved instance. Two
arms of the 2026-12-26 smoke (`framed-minimal` and `off-fresh`) died that way, and counting them
as unresolved understates the arm and blames the model for the machine's failure. #1205 already
classified a zero-step session that never began; a kill mid-run is the same host failure with a
different signature.

## What Changes

- An instance whose run exited by signal (137 for SIGKILL, or any `128 + signal` exit) with no
  `exit-code` file and no patch is classified as an infrastructure failure with kind `killed`,
  carrying the signal number and name, counted apart from resolved and unresolved and excluded
  from the arm's resolved count and per-resolve ratios.
- An instance that wrote an `exit-code` file is never classified as signal-killed, even when that
  code is a failure: it answered. A provider billing/auth wall, a recorded terminal event or a
  started session keeps its existing classification, and #1205's zero-step no-session rule still
  holds alongside this one.
- The adapter records the signal classification on its instance record and `run.json`; the
  orchestrator, baseline arm and FreeHand arm use the same classifier, and the summary names the
  signal and marks the run incomplete and failed.
- The paired print-overlay gate refuses a set holding a signal-killed arm: the pair's verdict is
  `incomplete`, no gain or loss is reported, and the gate section names the missing instance and
  its arm.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: adds the signal-killed infrastructure classification, its counting and
  summary/gate behaviour, and preserves the existing zero-step no-session rule beside it.

## Impact

- `scripts/eval/swebench_infra.py`, `scripts/eval/swebench_execution.py`,
  `scripts/eval/swebench_run.py`, `scripts/eval/swebench_run_support.py`,
  `scripts/eval/swebench_baseline.py`, `scripts/eval/swebench_freehand.py`.
- `tests/scripts/test_swebench_infra.py`, `tests/scripts/test_swebench_adapter.py`,
  `tests/scripts/swebench_adapter_support.py`, `tests/scripts/test_swebench_run.py`,
  `tests/scripts/test_swebench_phases.py`, `tests/scripts/test_swebench_freehand.py`,
  `tests/fixtures/swebench/infra/`.
- `eval/README.md` and the `benchmark-harness` spec through this change's delta.
- No product source, public API, NuGet package or session format changes.
