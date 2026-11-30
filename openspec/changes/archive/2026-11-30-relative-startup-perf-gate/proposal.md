## Why

The `perf (macos-latest)` startup gate compares one floor, taken once, against an absolute 300 ms
budget on a shared, hosted runner. A busy runner adds time to every measurement, so the same build
that floors at 136–139 ms locally reads 350–470 ms on the runner and the gate reddens for the
machine, not the tree: three misses in eight days (#1037, #1039, #1069), each triaged as the
machine, rerun and absorbed. The gate cannot tell "this build got slower" from "this runner was
busy", and a gate that every red needs a human to read is not measuring the tree.

## What Changes

- The `perf (macos-latest)` job measures the newest published release's `osx-arm64` binary and the
  freshly published head in the same job, on the same runner, moments apart, and gates on the
  **relative regression** instead of the absolute budget.
- The comparison fails when the head's floor is more than **25 %** slower than the release's floor
  (`PERF_MARGIN_PCT`, the starting value, revisited against the first weeks of real pairs).
- The method is fixed and written down: each binary measured twice, order release → head → head →
  release, each measurement `hyperfine` with 3 warmups and 20 runs, each binary's floor the fastest
  of its two measurements (its median the lower of the two), so a machine that drifts over the job
  moves both binaries alike.
- The absolute 300 ms budget stays as **information only**: head and release floors and medians plus
  the ratio are reported in the job summary and as a notice annotation, and a miss there never
  fails the step.
- The failure names both floors, both medians, the computed ratio and the margin, so a red is
  triaged from the run without a session.
- The method and the margin are documented where the perf gate is documented (`CONTRIBUTING.md`'s
  perf triage section), replacing the machine-first triage rule: a relative miss is a card against
  the startup path, a busy runner is not.
- The comparison is covered by tests: a head over the margin fails, a head inside it passes, an
  absolute-budget miss alone does not fail, and the reporting path carries both measurements and the
  margin.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repo-foundation`: the calibrated startup budget stops being the gate on the dedicated perf leg;
  the leg gates on a relative regression against the previous release measured in the same job, and
  the absolute budget becomes information.
- `ci-pipeline`: the budget-enforcement requirement covers the relative gate — the perf job's pair
  measurement, its notice-only absolute report, and the gate self-tests that pin both.

## Impact

- `scripts/perf.sh`: an optional reference binary (`PERF_REFERENCE` / second argument) turns the
  single-binary budget gate into the paired comparison; the single-binary path the verify legs use is
  unchanged.
- `.github/workflows/ci.yml`: the `perf` job fetches the newest published release's binary (through
  `scripts/published_release.py` and `install.sh`) and passes it to `perf.sh` with the margin.
- `tests/scripts/test_perf_comparison.py` and `tests/scripts/test_perf_workflow.py`: the comparison and
  reporting tests with stubbed hyperfine and binaries, and the job wiring that hands the comparison its
  reference.
- `CONTRIBUTING.md`: the perf triage section; `adr/`: a new addendum that supersedes the "measure
  the previous release in the same job" rejection in ADR 0005's floor addendum.
- No product code, no public API, no dependency changes.
