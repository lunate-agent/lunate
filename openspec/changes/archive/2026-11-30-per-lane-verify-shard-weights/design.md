## Context

The verify matrix runs four shards on Windows and Ubuntu and two on macOS, and every shard computes
its own slice from one committed table, `scripts/verify-shard-weights.tsv` (#1043). The table holds one
measurement: the four shards of a local `scripts/verify.sh --shard i/4` run on the reference Mac
(osx-arm64, Mac mini M4), plus the recorded `#primary` row of 110 s for shard 1's non-test steps.

The first push run that carried #1043 (`46242361928`, commit `903acb9d`, all four Windows shards green)
records the Windows lane at `796 / 227 / 676 / 590 s`, summed 2289 s. The run before it
(`46171409960`, commit `cbe65ecdd`) recorded `815 / 817 / 174 / 474 s`, summed 2280 s. So the pole fell
from 817 s to 796 s and its share from 35.8 % to 34.8 %, and a third of 2289 s is 763 s: the Windows
lane still misses by 33 s.

Two numbers in that run's own artifacts say why, and both are properties of the table, not of the
partition rule:

- `verify-timing-win-x64-1-of-4` carries `primary: 575 s` of its 796 s. The Windows leg spends 575 s
  on tools, build, publish, the startup budget, the perf budgets and the install/tool/extension
  roundtrips; the table plans that leg as 110 s and gives it ~221 s of test work on top.
- `verify-timing-win-x64-2-of-4` records 227 s of wall time for a shard whose only project is
  `Lunate.Extensibility.Testing.Tests`, which the table weighs at 480 s per culture pass. The run's own
  per-project record says 47 s, so the macOS-weighted partition parks it in a shard on its own and
  hands the other three everything else (676 s and 590 s against 227 s).

Neither can be fixed by a better assignment: the table says what it says. And the shared rows cannot
simply be raised to the Windows numbers either, because they are correct for the lane that recorded
them — the card requires the Ubuntu and macOS assignments to stay exactly as they are. The Windows
per-project records exist in the same artifacts (`verify-timing-win-x64-<shard>-of-4-<pass>-projects.jsonl`),
so the lane's own rows can be folded rather than estimated.

## Goals / Non-Goals

**Goals:**

- A lane partitions from the times its own runners measured, so the Windows lane's 575 s non-test
  pre-load pre-loads the Windows shard 1 instead of 110 s and its project rows are the Windows run's
  recorded times instead of the macOS reference ones.
- One committed table stays the only input, every shard still computes its own slice from it alone,
  and no lane's rows can move another lane's partition.
- The gate checks the third, the processing-time bound, completeness and determinism for every lane the
  table records, on whichever machine runs it, so a misbalanced lane is a red gate rather than a
  measurement someone reads later.
- Ubuntu and macOS partitions are byte-identical to today's.

**Non-Goals:**

- Changing the lane shard counts, the project-level unit of partition, the LPT rule, the recorder's
  artifact format, the verify matrix or `verify.ps1` (which runs the gate unsharded).
- Changing the Ubuntu or macOS assignment, including the Ubuntu lane's own 34.8 % pole: the card is
  about the Windows lane and says the other two do not move.
- Estimating a lane's project weights. A lane's rows are written by folding the records its own runs
  write; the Windows rows below are the push run's folded records, and a lane without rows of its own
  keeps partitioning from the recorded reference rows.

## Decisions

### The lane is part of the row's identity

A recorded wall time is a measurement of one machine (or one runner image) and one suite. The
repository already keys everything else it measures this way: the timing artifacts are named
`verify-timing-<rid>-<shard>-of-<count>`, the verify matrix carries `rid` per leg and exports it as
`RID`, and the startup budget and the publish directory are per-RID. The table follows: a project row
is either lane-agnostic (`<project><TAB><seconds>`) or lane-scoped (`<project>@<rid><TAB><seconds>`),
and the non-test pre-load likewise (`#primary` / `#primary@<rid>`).

Lookup is one function used by the partition, the loads and the gate: the lane-scoped row when the
table has one for the lane being partitioned, the lane-agnostic row otherwise, the default weight when
there is no row at all. The lane is `VERIFY_SHARD_RID`, defaulting to `RID`, so a CI leg partitions
from its own lane and a local run from the host's RID without new plumbing in `verify.sh`.

Alternatives considered and rejected:

- **One table per lane** (`verify-shard-weights-win-x64.tsv`, …). Three files with three headers, a
  fourth for the next lane, and the gate would have to enumerate files to know what to check. One file
  with a row scope keeps a single committed input and a single place a reviewer reads.
- **Raise the shared `#primary` to the Windows 575 s.** It fixes the Windows shard 1 by rebuilding the
  Ubuntu and macOS partitions around a number measured on another lane, which the card forbids and
  which makes the macOS two-shard comparison meaningless.
- **Derive Windows project weights from the macOS ones with a per-lane scale factor.** The 227 s shard
  proves the deviation is per project, not per lane: `Lunate.Extensibility.Testing.Tests` is 480 s a
  pass on macOS and about a fifth of that on Windows, while the project parked beside it is not scaled
  the same way. A single factor would reproduce the miss.

### The ladder: lane row, lane-agnostic row, default

A lane that has never recorded its weights keeps a defined partition, and adding a row for one lane
cannot leave another lane without one. The order is fixed and checked: the gate requires a `#primary`
row for the lane-agnostic scope and for every lane it checks, so shard 1's non-test work is never
planned as free in either.

### The fold writes the lane's rows

`scripts/shard-weights.sh weights --from <dir>` already reads a run's per-project records and its
shard-1 record. Those records name their `rid`. The fold now writes each recorded value into that
lane's scope (`<project>@<rid>`, `#primary@<rid>`), keeps the rows the run did not cover in the scope
they were in, and refuses a directory whose records name more than one lane — merging two lanes into
one row scope is the bug this change exists to remove. The output preamble names the lane as well as
the run, so the next reader sees which lane a set of numbers belongs to.

### The gate evaluates every lane

`scripts/gate-tests.sh` runs on every OS's shard 1, and each of those machines can fail the gate. If it
only checked its own lane, a Windows-only misbalance would be invisible on the Ubuntu and macOS legs
and vice versa. It therefore iterates the lane-agnostic scope plus every RID that appears in the table
and runs completeness, non-overlap, determinism, the `#primary` requirement, the longest-processing-time
bound and — at the Ubuntu and Windows count — the third for each of them, naming the lane in every
diagnostic. Two checks stay as they are: the macOS two-shard comparison and the pole report run on the
lane-agnostic rows only, because that is the recorded measurement they compare against the position
partition.

Alternatives considered: checking only the current machine's lane (cheap, but a lane can then only be
judged by its own leg); and checking only the lane-agnostic scope (today's behaviour, which cannot see
the Windows pre-load at all).

### The Windows pre-load and the Windows project rows land together

The Windows lane's 575 s is quoted from the run's own artifact (`verify-timing-win-x64-1-of-4`: 796 s
wall time less 221 s of tests), so `#primary@win-x64	575` is a recorded number, not an estimate. The
same run wrote one per-project record per shard and culture pass
(`verify-timing-win-x64-<shard>-of-4-<pass>-projects.jsonl`), and
`scripts/shard-weights.sh weights --from` folds the slower of each project's two passes into a
`<project>@win-x64` row. Both kinds of row are recorded numbers; neither is estimated.

Two properties of that recording had to be handled for the fold to write rows the table can hold:

- A Windows runner writes its module path with backslashes while the recorder compared it to a
  forward-slash `PWD`, so the root was never stripped and the `.dll` path was written twice
  (`D:\a\...\X.dll/D:\a\...\X.dll.csproj`). `record` now folds the module path to forward
  slashes, so the next Windows run records `tests/X.Tests/X.Tests.csproj`.
- The already-recorded artifacts keep the doubled shape. The fold maps that shape back to the project
  `lunate.slnx` declares (the module path cut at `/bin/`, then matched against the solution's project
  list), so a folded row is never a runner's absolute dll path and the stale-row check stays meaningful.

What the folded rows change: with the Windows pre-load alone and the reference project rows, shard 1's
planned load starts at 575 s and LPT plans 861 / 960 / 860 / 856 s of 3537 s (a 27.1 % pole). With the
Windows project rows the four-shard plan is 645 / 646 / 646 / 644 s of 2581 s, a 646 s pole (25.0 %)
where a third is 860 s. The deviation is per project, not per lane: `Lunate.Extensibility.Testing.Tests`
drops from 480 s to 47 s while `Lunate.Extensibility.Compile.Tests` rises from 29 s to 49 s and
`Lunate.Agent.Tests` from 22 s to 39 s, which is why a per-lane scale factor could not have reproduced
the spread. The gate prints these loads against the third and the processing-time bound, and that print
is what the next push run's artifacts are compared with.

### The architecture and its data flow

Lightweight C4, dynamic: one gate run, one lane, one table read.

```
  CI matrix leg (os, rid, i, n)
        |  RID=<rid>
        v
  +------------------------------------------+        +-----------------------------+
  | verify.sh --shard i/n                    |        | gate-tests.sh               |
  |  . test-parallel.sh                      |        |  for each lane in table:    |
  |    VERIFY_SHARD_RID <- RID               |        |    VERIFY_SHARD_RID=<rid>   |
  |    verify_shard_plan / _loads / _modules |<------>|    completeness, third, LPT |
  +------------------------------------------+        +-----------------------------+
        |        ^                                both read the same lookup:
        v        |                                  <key>@<rid>  else  <key>  else default
  dotnet test    |                                            ^
  (2 passes)     |                                            |
        |        |                              scripts/verify-shard-weights.tsv
        v        |                                            ^
  artifacts/verify-timing/                                    |
  verify-<rid>-<i>-of-<n>.json                                |
  verify-<rid>-<i>-of-<n>-<pass>-projects.jsonl               |
        |                                                     |
        +--> shard-weights.sh weights --from <dir> -----------+
               writes <project>@<rid>, #primary@<rid>
```

- Boundary: the table remains the only state the legs share, and it is committed, so a leg's assignment
  is a pure function of (table, lane, shard spec).
- The record path stays write-only for the run; nothing in the gate reads its own artifact back.

## Risks / Trade-offs

- **A lane's rows can be stale in a way the lane-agnostic rows were not.** The stale-row check covers
  lane-scoped rows too (project must exist in `lunate.slnx`), and a lane a run no longer has leaves rows
  the gate now checks — a deleted lane's rows fail loudly instead of silently. Refreshing is the same
  one command, directed at that lane's artifacts.
- **A Windows record whose project cannot be matched is left as written.** The fold only rewrites a
  record whose path ends in the solution project it names; an unmatched key stays a row the gate's
  stale-row check reports, rather than being silently dropped or guessed at.
- **The Windows rows are one run's measurement.** They are recorded from run `46242361928`, which ran
  the reference partition; a project's time varies with what it ran beside, so the next Windows run's
  records are the ones to fold. The table names the run, and the fold is the same one command.
- **Two lookups instead of one cost a second `grep` per row.** The table is 26 rows; the gate's own
  runtime is dominated by the builds and the recorder self-tests, not by this.
- **Rollback:** deleting the lane-scoped rows restores today's partition exactly, because every lane
  then falls back to the lane-agnostic rows; reverting the commits restores the single-scope lookup.

## Migration Plan

1. Land the lane-scoped lookup, the lane-aware fold, the per-lane gate checks and the Windows lane's
   own rows — `#primary@win-x64	575` and the `@win-x64` project rows folded from run `46242361928`'s
   artifacts — together, with the Ubuntu and macOS assignments unchanged.
2. The first push or nightly run after the merge records the Windows lane's shards again; that run is
   the card's "after" evidence.
3. Fold that run's `verify-timing-win-x64-*` records with
   `scripts/shard-weights.sh weights --from <dir>`, which writes `@win-x64` rows only and replaces
   these rows without moving another lane.

## Open Questions

None. The card's acceptance wants the "after" numbers from a push or nightly run on `main`; that run
can only happen after this change merges, so the pull request carries the recorded "before" numbers,
the Windows lane's folded rows and the gate's planned Windows loads, and says plainly that the measured
"after" is the first run on `main`.
