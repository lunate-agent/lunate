## Why

A macOS arm64 CI or release-smoke leg that GitHub cancels because no hosted runner was acquired in
time is currently retried once and then left red for a person to rerun by hand. The pool is bimodal,
not absent: run 51755591381 cancelled `smoke (macos-latest)` with no runner while Ubuntu and Windows
passed, and run 51784181530 cancelled `verify (macos-latest, 1/2)` while `verify (macos-latest, 2/2)`
and `perf (macos-latest)` were served in the same window. A second cancellation silently ends the
automatic recovery and leaves a release record reading `smoke: blocked` for a leg that never ran.

## What Changes

- Retry a capacity-cancelled run up to three attempts, two hours apart, through a scheduled re-check
  of recent CI and release-smoke runs. Only runs whose red jobs never acquired a runner are retried,
  and a job that ran and failed is never retried away.
- The third attempt is the last: a further capacity cancellation starts no fourth attempt and leaves
  the run red with the existing no-card note, unchanged.
- Once the three attempts are spent, a macOS leg that never acquired a runner (conclusion `cancelled`,
  `runner_name` empty, zero steps executed) counts as **not run** instead of **failed**: `ci-ok` and
  the smoke gate pass and carry the `not run (runner capacity)` note, and the release record reads
  `macOS smoke not run: capacity` rather than `smoke: blocked`.
- A macOS leg that ran and failed still blocks, and a cancelled Linux or Windows leg is still a failure.
- The flake retry keeps its single rerun and remains disjoint from the capacity retry.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: capacity retries extend to three attempts spaced two hours apart through a scheduled
  re-check, and `ci-ok` treats a never-acquired macOS leg as not run once that budget is spent.
- `distribution`: the release smoke gate treats a never-acquired macOS smoke leg as not run once the
  capacity budget is spent, carrying the capacity note.

## Impact

Affects `.github/workflows/ci-capacity-retry.yml`, `.github/workflows/ci.yml`,
`.github/workflows/smoke.yml`, `scripts/ci-issue-triage`, `scripts/nightly-issue.sh`,
`scripts/ci-ok.sh`, a new smoke gate decision script, workflow tests and fixtures, and the
OpenSpec ci-pipeline and distribution specs. No product source or public API changes.
