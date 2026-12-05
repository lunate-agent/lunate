## Context

`perf (macos-latest)` compares the freshly published head with the newest published release's binary
in one job, four hyperfine passes in the order release, head, head, release (ADR 0005's second
addendum). Each binary's floor is the faster of its two passes, and the step fails when
`head_floor * 100 > release_floor * (100 + PERF_MARGIN_PCT)`.

That statistic assumes interference is additive on both binaries *for the length of the four passes*.
Run 47501549878 showed the other shape: at `31089fd7` — the 0.9.0 release commit plus a docs and
release-hash commit — the step failed +77 % at attempt 1 (head floor 216 ms, release 122 ms) and +91 %
at attempt 2 (head 297 ms, release 155 ms). The same job had measured the same head code at 91 ms
against the release's 83 ms two hours earlier (run 47491597225), and a local `osx-arm64` publish of
this head against the swapped-in 0.9.0 asset measures 116 ms against 125 ms: the binaries are the same
code and the release asset is byte-for-byte the same shape (463,559,047 bytes, both). What changed
between the passes is the machine: the floors rose on both sides, the head's more, and the release's
floor came from the first pass — the quietest slot of a window in which the runner got busier
(attempt 1: head pass one 216 ms, head pass two 297 ms, twenty seconds apart).

Taking the minimum of two passes therefore does not cancel a drift; it picks each binary's *earliest*
quiet slot, and the release owns the earliest slot of all. The statistic reads the machine's ramp as
the head's regression.

## Goals / Non-Goals

**Goals:**

- A machine that drifts across the four passes cannot redden the leg, whichever direction it drifts.
- A head that is really slower than the release is still red, with the same numbers in the annotation.
- No extra measurement, no retry, no new input to the job, no change to the margin.

**Non-Goals:**

- Retuning `PERF_MARGIN_PCT` (25 %) or the absolute 300 ms budget. Both stay as they are; the
  incident moved neither.
- Changing the four passes, the 3 warmups, the 20 runs or the floor statistic.
- Making the gate immune to a burst shorter than the head's two passes; that is a rerun, and the
  annotation names both orders so the shape is recognisable.

## Decisions

### 1. The verdict is both orders, not the two minima

Every pass is compared with the release pass adjacent to it:

```
pass:      1          2          3          4
        release-a   head-a     head-b    release-b
             └── ratio_after ──┘            # head pass measured *after* a release pass
                           └── ratio_before ┘ # head pass measured *before* a release pass

red  ⟺  head-a > release-a * (1 + margin)  AND  head-b > release-b * (1 + margin)
```

A drift over the four passes lands in one order and not the other: a machine that gets busier gives
`ratio_after` the inflation and `ratio_before` the deflation, and a machine that gets quieter does the
reverse. A head that is really slower is over the margin in both. This uses the four passes the job
already takes.

*Alternatives considered.* Requiring only the worse order keeps today's false red. Comparing the two
minima is what failed. A mirrored retry (head, release, release, head, on a miss) would also absorb a
burst, but it re-measures on a red the ADR's second addendum already rejected a retry for, and this
card's evidence is a drift, not a burst. Grouping both binaries into one `hyperfine` invocation fixes
one order, which is the alternative ADR 0005's second addendum already rejected. Moving the verdict to
the medians would read the runner's middle, which the floor statistic exists to avoid.

### 2. The floored pair stays the reported measurement

The message keeps the numbers a reader triages with — head floor and median, release floor and median,
the ratio of the floored pair — and adds the two order ratios beside them. The floors stay the faster
of each binary's two passes (interference only adds time), so the report keeps meaning "what each
binary costs"; only the verdict stops reading that pair as the comparison.

### 3. No new input, no retry, no budget

The step, its environment (`BUDGET_MS`, `PERF_MARGIN_PCT`, `PERF_REFERENCE_VERSION`) and the workflow
matrix are unchanged, so the wiring tests keep their subject and the job costs the same. The verdict
changes inside `scripts/perf.sh`'s `compare_startup`.

## Risks / Trade-offs

- **A burst shorter than the two head passes still reddens both orders** → Mitigation: the annotation
  names both orders and both floors, so a burst is read as one; a rerun is the remedy, as for any
  measurement the job could not take.
- **A real regression that lands while the machine drifts the other way is missed** → Mitigation: the
  drift must exceed the regression in one order; the release workflow still gates the tag on the
  absolute 250 ms budget, `verify.sh` keeps the absolute budgets on every pull request, and the
  nightly's history is where a slow drift stays visible.
- **The report grows a clause** → Mitigation: the two order ratios replace nothing a reader used, and
  the gate self-tests pin the message shape.

## Migration Plan

None: no stored state, no session format, no public API. The change takes effect on the next push to
`main` or nightly that runs the leg.
