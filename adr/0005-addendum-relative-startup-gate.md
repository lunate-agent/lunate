# ADR-0005 (second addendum) — The startup gate compares the head with the previous release

- Status: accepted — 2026-11-30 (second addendum to ADR 0005; #1077)
- Date: 2026-11-30
- Relates to: ADR 0005 (startup budgets), ADR 0005 (addendum, the startup gate reads the floor),
  ADR 0008 (release build shape), ADR 0037 (the perf leg runs on a push to `main` and the nightly)
- Amends: ADR 0005; it takes the "baseline binary measured in the same job" alternative that the
  2026-10-25 addendum rejected "for now", and leaves its floor statistic, budgets and noise policy in
  force for the legs that measure one binary.

## Context

ADR 0005 calibrated an absolute startup budget per runner, and its 2026-10-25 addendum moved the gate
from the median to the fastest of 20 hyperfine runs, because a shared runner inflates the middle of a
distribution without touching its fastest sample. Both readings assume the machine's interference is a
burst the floor still sees through.

Three `main` pushes in eight days showed the other shape (#1037, #1039, #1069): a hosted macOS runner
that is slow for the length of the job raises the floor too — 346–467 ms against a 300 ms budget on
heads that floor at 136–139 ms in a local `osx-arm64` publish of the release shape and touch nothing on
the `--version` path. Both attempts of the noise policy share the runner, so the retry misses with the
first attempt, and every red needed a human to check the machine before it could be called a red. A gate
whose every failure is a machine question is not measuring the tree.

Interference is additive to both sides when both sides are measured on that machine: a runner busy for
the length of the job adds the same delay to the head and to its predecessor. An absolute budget taken
on another machine's quiet state cannot cancel that; a ratio measured in the same job does. The 2026-10-25
addendum named exactly this as the fallback ("publish a baseline binary alongside the branch and compare
the two floors"), rejected then because it doubled the publish cost on every leg — which the dedicated
`perf (macos-latest)` job, added later and running nothing else, already pays once.

## Decision

1. **The gate is the ratio.** `perf (macos-latest)` measures the newest published release's `osx-arm64`
   binary and the freshly published head in the same job, on the same runner, and fails when the head's
   floor is more than the margin slower than the release's floor. The margin starts at 25 %
   (`PERF_MARGIN_PCT`) and is revisited from the first weeks of real pairs.
2. **The method is fixed and written down**: each binary is measured by one `hyperfine` invocation with
   3 warmups and 20 runs; the order is release, head, head, release; each binary's floor is the fastest
   of its two measurements, its median the lower of the two. The paired order cancels a machine that
   drifts over the four measurements, and a common-mode slowdown cancels in the ratio.
3. **The statistic stays the floor.** A relative gate over the median would still read the runner's
   middle; the floor already estimates what the binary costs, and the ratio removes what the floor
   cannot.
4. **No retry on a relative miss.** The noise policy separates a burst from a sustained slowdown in one
   measurement on one machine; the pair is measured on the same machine moments apart, so a second pair
   would only add time to a red. The single-binary path the verify legs use keeps its retry.
5. **The absolute budget stays as information.** The job summary and a notice annotation carry the head's
   and the release's floors and medians, the ratio, the margin and the budget; they never fail the step.
   The verify legs' absolute budgets (ADR 0005) are unchanged, including macOS's measure-not-enforce leg.
6. **The reference cannot be skipped.** A release binary that cannot be fetched, run or measured fails
   the step and is named in the annotation; the leg never falls back to the absolute budget, which would
   restore the gate this addendum replaces.

## Alternatives considered

- **Raise the macOS budget to the busy runner's numbers (~470 ms).** Rejected: the quiet floor is
  136–177 ms, so a budget that absorbs a starved runner stops detecting a doubling of the real cost.
- **Keep the absolute gate and rely on triage.** Rejected by the incident record: every miss was
  triaged as the machine and rerun, and the gate never once distinguished the two causes itself.
- **Compare with the head of `main`, built in the job.** Rejected: it does not answer "did this change
  make startup slower than what users run"; the published release is the binary users have, in the
  release build shape, fetched from the release itself.
- **Batch the two binaries into one hyperfine invocation** (both commands, one process). Rejected: it
  fixes one order, so a warming or cooling machine reads into the second command; two balanced passes
  cost seconds more and cancel the drift instead.
- **Auto-tune the margin from history.** Rejected for now: the first weeks of pairs are the data the
  maintainer sets it from (the card's owner step), and a self-tuning gate cannot be reviewed.

## Consequences

- A busy runner no longer reddens the gate; a real startup regression still does, because it moves the
  head's floor relative to the release's.
- A regression that lands together with a release carrying the same slowdown cancels; the absolute
  budget in the report and the nightly's history are where a slow drift stays visible.
- The perf leg gains a network dependency on the release asset (checksum-verified, the same asset the
  installer resolves) and roughly ten seconds of extra hyperfine time on a job that publishes twice.
- The margin is a judgement, not a measurement, until the observed spread replaces it. 25 % is the
  starting value; the card records the follow-up.
- `CONTRIBUTING.md`'s perf triage changes from "check the machine first" to "a relative miss is a card
  against the startup path; a busy runner is not a miss".
