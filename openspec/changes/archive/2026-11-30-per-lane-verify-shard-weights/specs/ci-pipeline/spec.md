# CI pipeline delta — lane-scoped verify shard weights

## MODIFIED Requirements

### Requirement: Weight-aware verify shard partition

The test phase SHALL partition the solution's test projects across the shards by recorded wall time,
not by position in the project list. The unit of partition SHALL be one `lunate.slnx` test project:
both culture passes of a project SHALL run in the same shard, so every test project appears in exactly
one shard. The partition SHALL place projects largest recorded weight first, each into the
currently least-loaded shard, with a deterministic tie-break, so a heavy suite is not parked whole
beside several light projects. The process-bound half of the Coding suite SHALL be its own test
project, `Lunate.Coding.Process.Tests`, compiled from the Bash and Process test files, so one shard
never carries the whole slow suite.

The only input to the partition SHALL be `scripts/verify-shard-weights.tsv`: one recorded wall time per
test project, in seconds, for one culture pass, counted twice because both passes run in that
project's shard. The table SHALL also record the wall time of shard 1's non-test steps, which SHALL
pre-load shard 1's assignment, because that leg pays publish, the startup budget, the install and tool
roundtrips, the formatting, documentation and public-API checks on top of its tests. It SHALL be one
committed table, and a shard SHALL compute its own assignment from it alone, never from another shard,
so the shards of a lane agree without coordination.

A recorded weight is a measurement of one lane, and the table SHALL let a row say which lane measured
it: a project row SHALL be writable as `<project>@<rid>` and the non-test pre-load as `#primary@<rid>`,
each recording that lane's own value. A lane in a partition SHALL use its own lane-scoped row where
the table has one, and the lane-agnostic row otherwise, so a lane partitions from the times its own
runners measured and no lane borrows another lane's measurement where its own is recorded. The
lane-agnostic rows SHALL remain the recorded reference measurement and SHALL be what a lane without
rows of its own partitions from, so a lane that has never recorded its weights keeps a defined
partition. Reading a lane's scope SHALL change no other lane's assignment: adding a lane-scoped row
SHALL leave every other lane's partition byte-identical, and the gate SHALL check that.

A test project with no row in the table SHALL be assigned the default weight, so adding a test project
never fails the gate; a row naming a project that is not in `lunate.slnx` SHALL fail
`scripts/gate-tests.sh`, so the table cannot drift away from the solution. A lane-scoped row SHALL be
checked the same way, and it SHALL name a project the solution has and a lane the workflow runs.
Weight errors SHALL affect the balance only: every test project SHALL be assigned to exactly one shard
whatever the weights say.

The CI matrix SHALL run the Ubuntu and Windows lanes at the manual dispatch's shard count -- four
unless it picks another -- and SHALL keep the macOS lane at its cap of two shards, so macOS never gains
a third. At the Ubuntu and Windows count, no shard SHALL carry more than one third of its lane's summed
recorded weight, counting shard 1's non-test pre-load in both the shard and the lane, and each lane's
third SHALL be checked against its own rows, so a lane whose own measurement makes it the pole is a
gate failure rather than a number another lane's rows hide. A dispatch that
picks fewer shards is a baseline measurement: below four the third cannot be met by any partition,
because two shards always leave one carrying at least half the lane. The macOS lane's acceptance is the
best wall time within two shards instead: both the position and the weight partition SHALL be measured
at two shards, and the measured busiest-shard wall times SHALL be recorded before and after, so the
acceptance is a measurement rather than a prediction. Its two-shard partition SHALL also be no heavier
-- in its busiest shard's summed recorded weight, and in the wall time its heaviest project predicts --
than the position partition it replaced, which is the gate's own comparison. At every shard count `n`
the busiest shard SHALL stay within the
longest-processing-time bound, `(4n-1)/(3n)` of the larger of the lane's fair share and its heaviest
project (shard 1's non-test pre-load included), because no partition can beat a single project heavier
than the fair share; at four shards that is 31.25 % when the fair share is the larger term, which is
stricter than the third. Every shard SHALL own at least one test project at every shard count the CI
matrix runs, because a shard that runs nothing is not a shard.

`scripts/gate-tests.sh` SHALL enforce the partition per lane, for the lane-agnostic scope and for every
lane the table names: for each shard count in use it SHALL check that every test project, with both
culture passes, is in exactly one shard, that no shard is empty, that
the partition is byte-identical across calls, and that both the third and the longest-processing-time
bound hold; it SHALL fail naming the lane, the shard and the weight when any of them does not. It SHALL
require a `#primary` row for every lane it checks, so shard 1's non-test work is never planned as free.
It SHALL read every
lane's shard count from the workflow and fail when the Ubuntu or Windows lane is below four, where the
third cannot hold, or when the macOS lane is not at its two-shard cap; it SHALL report the Ubuntu and
Windows pole against the third and the macOS two-shard pole against the position partition it replaced.
Because the gate must be able to fail a lane on any machine, it SHALL evaluate every lane's rows on
every leg, not only the leg's own lane.

Every gate run SHALL record the wall time of each test project it runs, next to the per-shard record
`scripts/shard-timing.sh` already writes, one record per shard and culture pass so that a shard which
ran both passes keeps both. Recording SHALL be attempted on every gate run. That recording SHALL also
cover a pass that fails after its retry budget and each pass of the opt-in pooled runner, because those
runs executed their projects before the leg exited. A failure to record SHALL NOT fail the gate --
timings are telemetry, never a product check -- but it SHALL be a visible warning in the job log and in
the step summary, and the partition SHALL fall back to the last known weights in
`scripts/verify-shard-weights.tsv`, which a failed run does not refresh.
`scripts/shard-weights.sh weights --from <dir>` SHALL fold such records back into
`scripts/verify-shard-weights.tsv`, taking a project's slower recorded pass, so a real run refreshes
the weights instead of anyone estimating them. The fold SHALL write each recorded value into the scope
of the lane the records name -- `<project>@<rid>` and `#primary@<rid>` -- so refreshing one lane's
weights never moves another lane's partition, and it SHALL refuse a directory whose records name more
than one lane rather than merging two lanes into one row scope. A record SHALL name its project as
`lunate.slnx` spells it, relative to the checkout, whichever path shape the recording runner wrote: the
recorder SHALL fold a Windows module path's backslashes to the form the root comparison reads, and the
fold SHALL map a recorded module path back to the project the solution declares, so a folded row is
never a runner's absolute dll path.

#### Scenario: A heavy suite is split into projects instead of one shard carrying it whole

- **GIVEN** the Coding suite whose process-bound tests dominate the Windows lane
- **WHEN** `lunate.slnx` test projects are enumerated
- **THEN** the Bash and Process test files belong to `Lunate.Coding.Process.Tests`, a separate test project from `Lunate.Coding.Tests`, and each is planned as one project in one shard

#### Scenario: No shard exceeds a third on Ubuntu and Windows

- **GIVEN** the recorded weight table
- **WHEN** the four-shard partition the Ubuntu and Windows lanes run is computed
- **THEN** every shard's weight, including shard 1's non-test pre-load, is at most one third of the summed weight of that lane's shards, each lane evaluated against its own rows

#### Scenario: A lane's own pre-load is what its partition plans

- **GIVEN** a table whose lane-agnostic `#primary` row is one lane's recorded non-test time and whose `#primary@win-x64` row records the Windows lane's own, larger pre-load
- **WHEN** the Windows four-shard partition is computed
- **THEN** shard 1's load starts at the `#primary@win-x64` value, so the Windows leg that pays publish, the budgets and the roundtrips is planned with the time it actually spends, and the lane-agnostic partition is unchanged

#### Scenario: A lane with no rows of its own keeps the reference partition

- **GIVEN** a table with no lane-scoped rows for the Ubuntu or macOS lane
- **WHEN** either lane's partition is computed
- **THEN** it uses the lane-agnostic rows, and its assignment is byte-identical to the assignment computed before any lane-scoped row was added

#### Scenario: Recording one lane's weights does not move another lane

- **GIVEN** a Windows run's per-project and non-test records
- **WHEN** `scripts/shard-weights.sh weights --from` folds them into the table
- **THEN** every row it writes names `@win-x64`, the lane-agnostic rows and the Ubuntu and macOS partitions are unchanged, and a directory whose records name two lanes is refused

#### Scenario: The gate fails a lane whose own rows put it over the third

- **GIVEN** a table whose lane-agnostic rows are inside the third and whose `#primary@win-x64` row pushes one Windows shard over it
- **WHEN** `scripts/gate-tests.sh` checks the partition
- **THEN** it fails, naming the Windows lane and the shard, on any machine it runs on

#### Scenario: macOS keeps its two-shard cap

- **GIVEN** the CI matrix's verify legs
- **WHEN** the plan decides the legs for a push, the nightly or a manual dispatch
- **THEN** `ubuntu-latest` and `windows-latest` each have the dispatch's shard count - four unless the dispatch picks another - and `macos-latest` has two shards, never a third

#### Scenario: macOS's weight partition is no worse than the position partition within two shards

- **GIVEN** the recorded weight table and the two-shard partition the macOS lane runs
- **WHEN** `scripts/gate-tests.sh` compares it with the position partition it replaced
- **THEN** the weight partition's busiest shard carries no more recorded weight, and its heaviest project predicts no more wall time, and the gate reports both numbers

#### Scenario: A lane given the wrong shard count fails the gate

- **GIVEN** a workflow whose macOS lane runs three shards, or whose Ubuntu or Windows lane runs two
- **WHEN** `scripts/gate-tests.sh` reads the lanes' shard counts
- **THEN** it fails and names the lane, because macOS's cap is two and the third leaves no room below four shards

#### Scenario: The partition is complete and non-overlapping for every shard count

- **GIVEN** a shard count of 1, 2, 3 or 4 and any lane the table records rows for
- **WHEN** the shards' assignments are collected
- **THEN** every `lunate.slnx` test project appears in exactly one shard, its default-culture and de-AT passes run in that shard, and every shard owns at least one project

#### Scenario: The partition is deterministic

- **GIVEN** the same weight table, lane and shard count
- **WHEN** the assignment is computed twice
- **THEN** both runs print the same shards in the same order, on every platform

#### Scenario: A new test project gets the default weight instead of failing the gate

- **GIVEN** a test project in `lunate.slnx` with no row in the weight table
- **WHEN** the partition is computed and the gate self-tests run
- **THEN** the project is assigned the default weight, it appears in exactly one shard, and the gate does not fail

#### Scenario: A weight row for a project the solution no longer has fails the gate

- **GIVEN** a weight table row, lane-scoped or not, naming a test project that is not in `lunate.slnx`
- **WHEN** `scripts/gate-tests.sh` runs the partition checks
- **THEN** it fails and names the stale row, so the table is refreshed with the project list

#### Scenario: Shard 1's non-test work is not planned as free

- **GIVEN** the recorded weight table
- **WHEN** the partition checks run
- **THEN** every lane the gate checks has a `#primary` row, its own or the lane-agnostic one, and shard 1's load includes that recorded non-test time

#### Scenario: A real run records per-project wall times

- **GIVEN** a gate run that executed test projects
- **WHEN** the run finishes
- **THEN** `artifacts/verify-timing/` holds a per-project record naming each project's wall time beside the shard's own record, and `scripts/shard-weights.sh weights --from` folds it into a weight table

#### Scenario: A failed pass still records its projects

- **GIVEN** a gate run whose default or de-AT pass fails after its retry budget, or an opt-in pooled run
- **WHEN** the pass finishes
- **THEN** its per-project records are written for every project it ran before the leg exits, so a red run's wall times are not lost

#### Scenario: A failed recording is a warning, never a red gate

- **GIVEN** a gate run whose per-project recorder fails on a culture pass
- **WHEN** the pass finishes
- **THEN** the warning is visible in the job log and in the step summary, the gate stays green, and the partition still plans from the last known weights in `scripts/verify-shard-weights.tsv`

#### Scenario: A Windows runner records the project, not the dll path

- **GIVEN** a module summary whose path uses backslashes, as a Windows runner writes it
- **WHEN** `scripts/shard-weights.sh record` records it
- **THEN** the record names `tests/<Name>/<Name>.csproj`, the project relative to the checkout, not the module's absolute dll path

#### Scenario: A recorded module path folds onto the project lunate.slnx has

- **GIVEN** a per-project record whose project is a Windows module path, `D:\a\...\X.Tests.dll/D:\a\...\X.Tests.dll.csproj`, the shape a recorder wrote before the path handling was normalized
- **WHEN** `scripts/shard-weights.sh weights --from` folds it
- **THEN** the row it writes is `tests/X.Tests/X.Tests.csproj@win-x64` with the recorded seconds, and no row is a runner's absolute path

#### Scenario: A shard's two culture passes are both kept

- **GIVEN** a shard that ran its default-culture pass and its de-AT pass
- **WHEN** the run records the per-project wall times
- **THEN** it writes one record for each pass, neither pass replacing the other, and the fold takes the project's slower recorded pass
