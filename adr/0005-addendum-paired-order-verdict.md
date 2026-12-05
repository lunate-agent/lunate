# ADR-0005 (third addendum) — The startup gate reads both measurement orders

- Status: accepted — 2026-12-05 (third addendum to ADR 0005; #1101)
- Date: 2026-12-05
- Relates to: ADR 0005 (startup budgets), ADR 0005 (addendum, the startup gate reads the floor),
  ADR 0005 (second addendum, the gate compares the head with the previous release), ADR 0008 (release
  build shape), ADR 0037 (the perf leg runs on a push to `main` and the nightly)
- Amends: ADR 0005's second addendum, decision 2 (the method) and its gate; the four passes, the floor
  statistic, the margin, the absolute budget as information and the no-retry rule stay in force

## Context

The second addendum replaced the absolute budget on `perf (macos-latest)` with a ratio measured in the
same job: the newest published release's binary and the freshly published head, four `hyperfine` passes
in the order release, head, head, release, each binary's floor the faster of its two passes, the step
red when `head_floor * 100 > release_floor * (100 + PERF_MARGIN_PCT)`. Its premise is that interference
is additive to both sides when both sides are measured on that machine, so the runner cancels in the
ratio and a drift over the four passes moves both binaries alike.

Run 47501549878 broke that premise on `main` (#1101). `31089fd7` is the 0.9.0 release commit plus a
docs and release-hash commit, so the head and the 0.9.0 asset it was compared with are the same code:
a local `osx-arm64` publish of the head measures 116 ms against the swapped-in release's 125 ms, and
both single-file bundles are the same size to the byte (463,559,047). The leg failed twice anyway —
attempt 1 head floor 216 ms against the release's 122 ms (+77 %), attempt 2 head 297 ms against 155 ms
(+91 %) — while the same job had measured the same head code at 91 ms against the release's 83 ms two
hours earlier (run 47491597225).

The floors rose on both sides and the release's rose less, because the release's floor came from the
first pass and the head's from the two in the middle: in attempt 1 the head's two passes read 216 ms
and 297 ms twenty seconds apart, a runner getting busier, not a binary getting slower. The minimum of
two passes does not cancel a drift — it awards each binary its *earliest* quiet slot, and the release
owns the earliest slot of all. The statistic read the machine's ramp as the head's regression, and both
attempts of the run paid a 45-minute job to say so.

## Decision

1. **The verdict is measured in both orders.** The head must be over the margin against the release
   pass measured *before* it **and** against the release pass measured *after* it: the step fails only
   when `head_a * 100 > release_a * (100 + margin)` and `head_b * 100 > release_b * (100 + margin)`.
   A drift that grows over the four passes inflates one order and deflates the other, so it cannot
   redden the step; a head that is really slower is over the margin in both orders.
2. **The floored pair stays the reported measurement.** Every message keeps the head's and the
   release's floors and medians and the ratio of the floored pair, and adds the two order ratios, so a
   red and a pass that drifted are both read from the run's annotation and summary.
3. **Nothing else moves.** Four passes in the same order, 3 warmups and 20 runs, the floor statistic,
   `PERF_MARGIN_PCT` at 25 %, the absolute budget as information only, and no retry on a relative miss.

## Alternatives considered

- **Raise the margin so the observed spread fits.** Rejected: the observed ratio was +91 % on unchanged
  code, so no margin that a real regression must still cross would cover it, and the repository's rule
  is never to move the margin to clear a red.
- **Require only the worse of the two orders.** Rejected: that is today's gate, and today's gate reddens.
- **Keep the minima and add a mirrored retry (head, release, release, head) on a miss.** Rejected: the
  second addendum's decision 4 refuses a retry on a relative miss, and this evidence is a drift over
  the window, which the paired orders answer without another measurement; a retry would also double the
  hyperfine time of every red.
- **One `hyperfine` invocation carrying both binaries.** Rejected already by the second addendum: it
  fixes one order.
- **Gate on the medians.** Rejected: the median reads the runner's middle, which is what the floor
  statistic exists to avoid.
- **Compare with a baseline measured on the nightly's own history.** Rejected: it needs stored state
  across runs on a hosted runner, and the release asset is the binary users have.

## Consequences

- A machine that drifts across the four passes no longer reddens `main`; the two order ratios record
  that it did.
- A regression that lands together with a drift large enough to carry one order under the margin is
  missed by this leg. The release workflow's absolute 250 ms gate on the tag, `verify.sh`'s absolute
  budgets on every pull request and the nightly's history are where such a drift stays visible.
- A burst shorter than the head's two passes still reddens both orders; the annotation names both, so
  it is read as a burst and rerun rather than filed against the startup path.
- The job's cost, inputs, matrix and margin are unchanged.
