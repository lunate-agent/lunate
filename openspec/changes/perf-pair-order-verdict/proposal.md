## Why

`perf (macos-latest)` read a +91 % regression at `31089fd7` — a head whose only difference from the
release it was compared with is a docs and release-hash commit — and read +77 % again on the rerun's
different runner. The head's own binaries measured 116 ms against the release's 125 ms in a local
`osx-arm64` publish, and the same job had measured the same head code at 91 ms against the release's
83 ms two hours earlier. The gate is right that the machine is not the tree; its statistic is not:
each binary's floor is the faster of its two passes, the release owns the first pass, and a machine
that gets busier over the four passes hands the release the quietest measurement and the head the
middle two. The ratio then reads the drift as the head's regression (#1101, run 47501549878).

## What Changes

- The verdict is **both orders**, not the two minima: the leg reddens only when a head pass is over the
  margin against the release pass measured *before* it **and** a head pass is over the margin against
  the release pass measured *after* it. A drift that grows over the four passes lands on one side only
  and no longer reddens; a head that is really slower is over the margin both ways.
- Every message — the failure annotation, the notice and the job summary — names both order ratios
  beside the two floored measurements, so a red and a green that drifted are read from the run.
- The absolute budget stays information, the margin stays 25 %, the four passes (release, head, head,
  release), 3 warmups and 20 runs stay as they are, and there is still no retry on a relative miss.
- This is a decision change to ADR 0005's second addendum, carried as a third addendum.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: the "Relative startup enforcement in CI" requirement changes from "the head's floor
  over the margin against the release's floor" to "the head over the margin in both measurement
  orders", with a scenario for a machine that drifts over the four passes and an amended red scenario.

## Impact

- `scripts/perf.sh` (`compare_startup`), `tests/scripts/test_perf_comparison.py`.
- `.github/workflows/ci.yml`: comments only — the step's inputs and matrix are unchanged.
- `adr/0005-addendum-paired-order-verdict.md` (new third addendum), `CONTRIBUTING.md`'s perf triage.
- No product code, no public API, no new dependency.
