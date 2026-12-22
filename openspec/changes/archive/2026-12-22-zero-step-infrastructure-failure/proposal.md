## Why

A SWE-bench instance that ends with no session — an image pulled, no model call, an empty
collector log and no trajectory — is currently counted as an ordinary unresolved arm result. In
run `1154-overlay-1215`, 51 of 108 instance runs were zero-step, so a paired comparison read host
failures as capability losses and the gate could give a verdict from a set it cannot trust. One of
those instances was a stale container name left by an earlier run, which surfaced as a per-instance
failure in the middle of the sample.

## What Changes

- An instance that ends with no session is classified as an infrastructure failure (`no_session`):
  it is counted apart from resolved and unresolved in the arm and run summary, excluded from the
  arm's resolved count, and named in the rendered report.
- A run holding an infrastructure failure reports incomplete, `failed: true`, `complete: false` and
  exits nonzero, so the run's hold is not released as finished while its set is incomplete.
- The print-overlay gate refuses to give a verdict on a set holding an infrastructure failure: the
  pair is `incomplete` and the report names the missing instances instead of reporting a delta.
- A container pre-flight checks the container name each Lunate instance will use before any sample
  instance starts, and fails the run naming the stale container and its container id.
- Provider billing/auth walls keep their existing stop behaviour; a rate limit or other run error
  that records its own terminal event keeps its current classification.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: adds the no-session infrastructure classification, the separate summary
  counts and report names, the incomplete run and gate refusal, and the stale-container pre-flight;
  clarifies that a recorded limit or run error keeps its existing classification.

## Impact

- `scripts/eval/swebench_infra.py`, `scripts/eval/swebench_execution.py`,
  `scripts/eval/swebench_run.py`, `scripts/eval/swebench_run_support.py`,
  `scripts/eval/swebench_baseline.py`, new `scripts/eval/swebench_containers.py`.
- `tests/scripts/test_swebench_infra.py`, `tests/scripts/test_swebench_phases.py`,
  `tests/scripts/test_swebench_run.py`, `tests/scripts/test_swebench_adapter.py`,
  `tests/scripts/swebench_adapter_support.py`.
- `eval/README.md` and the `benchmark-harness` spec through this change's delta.
- No product source, public API, NuGet package or session format changes.
