## Why

#1043 partitioned the verify shards by recorded weight, and the first push run that carried it
(`46242361928`, commit `903acb9d`) records the Windows lane at `796 / 227 / 676 / 590 s`, summed
2289 s: the pole falls from 817 s to 796 s but is still 34.8 % of the lane, where a third is 763 s.
The cause is the table's provenance: `scripts/verify-shard-weights.tsv` holds one measurement, taken
on the macOS reference machine, and every lane partitions from it. The Windows leg's own record says
why that cannot land — shard 1's `verify-timing-win-x64-1-of-4` artifact carries `primary: 575 s` of
its 796 s, so the non-test pre-load is 5× the table's 110 s, and the table's heaviest project
(`Lunate.Extensibility.Testing.Tests`, 480 s a pass on macOS) is 47 s in the Windows record, yet the
macOS-weighted partition gives it a shard of its own at 227 s of wall time while shard 3 carries 676 s.

A single shared table cannot express that, and raising the shared numbers is not available either:
the macOS record is right for macOS, and the card requires the Ubuntu and macOS assignments to stay
as they are.

## What Changes

- Make the weight table **lane-scoped**: a row may name the lane it was measured on
  (`<project>@<rid>`, `#primary@<rid>`), and the lane-agnostic row stays the fallback. A lane
  partitions from its own rows; a lane with none keeps the recorded reference rows, so the Ubuntu and
  macOS assignments are byte-identical to today's.
- Record the Windows lane's measured non-test pre-load in the table (`#primary@win-x64	575`), quoted
  from the `verify-timing-win-x64-1-of-4` artifact of run `46242361928` (796 s wall − 221 s of tests).
  The Windows partition then stops planning shard 1's publish, budgets and roundtrips as 110 s and
  stops handing it ~221 s of test work, which is what puts it over the third.
- Fold that same run's per-project records into `<project>@win-x64` rows, so the Windows partition
  plans its projects from the Windows times instead of the macOS reference ones — the 227 s shard of
  `Lunate.Extensibility.Testing.Tests` is the visible cost of the mismatch (480 s on the reference
  rows, 47 s in the Windows record). The fold maps the doubled absolute dll path those records carry
  (the Windows recorder compared a backslash module path to a forward-slash root) back to the
  `lunate.slnx` project, and `record` writes the relative project on every platform from now on.
- Teach `scripts/shard-weights.sh weights --from` to fold a run's records into its **own lane's** rows
  (`<project>@<rid>`, `#primary@<rid>`), so a Windows run's per-project records replace the macOS proxy
  for the Windows lane alone and cannot move the Ubuntu or macOS partition. A recorded module path is
  written as the `lunate.slnx` project it names, whichever path shape the recording runner wrote.
- Teach `scripts/gate-tests.sh` to check the partition **per lane**: completeness, non-overlap,
  determinism, the `#primary` row, the longest-processing-time bound and the third are checked for
  every lane the table names plus the lane-agnostic scope, so a misbalanced Windows partition fails
  the gate on any machine that runs it.
- Keep everything else: one committed table read by every lane, no coordination between shards, the
  same project-level unit, the same lane shard counts, and weights that decide balance only.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: the weight-aware verify shard partition reads lane-scoped weights where the table
  records them, records and folds a lane's non-test pre-load and project weights per lane, and the
  gate checks the third and the processing-time bound against each lane's own rows.

## Impact

`scripts/verify-shard-weights.tsv`, `scripts/test-parallel.sh`, `scripts/shard-weights.sh`,
`scripts/gate-tests.sh`, the verify matrix's comment in `.github/workflows/ci.yml`, and the
descriptions of the table in `CONTRIBUTING.md` and `docs/dev/guide.md`. No product code, no public
API, no session format, no dependency, no new package. The Ubuntu and macOS partitions are unchanged
by construction (they keep the rows they use today); the Windows lane's project rows are its own
recorded times, folded from run `46242361928`'s `verify-timing-win-x64-*` artifacts.
