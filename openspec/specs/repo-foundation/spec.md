# repo-foundation Specification

## Purpose
The repository's build-and-verification contract: every Lunate project builds on .NET 10 with warnings as errors, the project graph stays downward-only, the core libraries' public surface is tracked, and one command (`scripts/verify.sh`) decides whether the repository is done. Later capabilities extend this contract rather than rebuilding it.

## Requirements

### Requirement: Clean build contract
The repository SHALL build all projects on .NET 11 with compiler warnings treated as errors.

#### Scenario: Clean checkout builds
- **GIVEN** a clean checkout with the pinned .NET SDK installed
- **WHEN** `dotnet build` runs
- **THEN** every project compiles with zero warnings and the command exits zero

#### Scenario: A warning fails the build
- **GIVEN** a source change that introduces a compiler warning
- **WHEN** `dotnet build` runs
- **THEN** the build fails and reports the warning as an error

### Requirement: Enforced layering
Project references SHALL point only downward in the architecture: `Lunate.Ai` ← `Lunate.Agent` ← `Lunate.Protocols` / `Lunate.Coding`, and `Lunate.Tui` SHALL reference no other Lunate project. `Lunate.Agent` SHALL reference, at runtime, only `Microsoft.Extensions.AI.Abstractions` and the BCL in addition to `Lunate.Ai`; build-only packages with `PrivateAssets="all"` are exempt. The architecture test SHALL enforce both the project-reference and the package rules.

#### Scenario: Upward reference is rejected
- **GIVEN** a project graph containing an upward reference, e.g. `Lunate.Ai` → `Lunate.Agent`
- **WHEN** the architecture test runs
- **THEN** it fails and names the offending reference

#### Scenario: The real graph passes
- **GIVEN** the repository's actual project graph
- **WHEN** the architecture test runs
- **THEN** it passes

#### Scenario: A runtime package outside the allowed set fails the architecture test
- **GIVEN** a runtime package reference added to `Lunate.Agent` (no `PrivateAssets="all"`) outside the allowed set
- **WHEN** the architecture test runs
- **THEN** it fails and names the offending package

### Requirement: Version entry point
`Lunate.Coding` SHALL provide `lunate --version`, printing the product version and exiting zero within the startup budget.

#### Scenario: Version flag on the published binary
- **GIVEN** the published single-file `lunate` binary
- **WHEN** it is invoked with `--version`
- **THEN** it prints the version, exits 0, and startup stays within the configured budget

### Requirement: Verification gate
`scripts/verify.sh` SHALL run build, tests, single-file publish, startup budget, formatting (CSharpier), documentation lint and public API checks, and SHALL exit non-zero on any failure.

#### Scenario: Green on the skeleton
- **GIVEN** the skeleton repository
- **WHEN** `scripts/verify.sh` runs
- **THEN** it completes with `verify: OK`

#### Scenario: Budget breach turns the gate red
- **GIVEN** an artificially low startup budget (`BUDGET_MS=1`)
- **WHEN** `scripts/verify.sh` runs
- **THEN** it exits non-zero and reports the startup budget exceeded

### Requirement: Public API visibility
Library projects SHALL track their public surface in `PublicAPI.Shipped.txt` / `PublicAPI.Unshipped.txt`, and verification SHALL fail when an existing `Shipped` file is edited or deleted relative to the merge base with `main` (or the branch base where a remote is unavailable). Adding a new tracking file for a project is the bootstrap path and SHALL NOT trip the gate.

#### Scenario: Shipped API change is caught
- **GIVEN** a committed or uncommitted edit, or a deletion, of an existing `PublicAPI.Shipped.txt` on a branch
- **WHEN** `scripts/verify.sh` runs
- **THEN** it exits non-zero and shows the diff relative to the merge base with `main`

#### Scenario: A new tracking file passes
- **GIVEN** a branch that adds a `PublicAPI.Shipped.txt` for a project that had none
- **WHEN** `scripts/verify.sh` runs
- **THEN** the gate passes, and the new file's surface entries still go through review as a new file

### Requirement: Calibrated performance budgets

The absolute startup budget SHALL stay calibrated per environment from measured baselines (dev machines and each CI runner) and re-calibrated when a baseline shifts; budgets SHALL keep documented headroom above the measured median. The startup gate SHALL be the head's regression against the newest published release instead of that budget: the dedicated perf leg SHALL fail when the head's floor is slower than the release's floor measured beside it in the same job by more than the configured margin (25 % as the starting value, `PERF_MARGIN_PCT`), and SHALL pass at or below that margin. The absolute budget SHALL be reported beside the floors and medians as information and SHALL NOT fail that step.

#### Scenario: Budgets reflect measured baselines
- **GIVEN** measured startup medians for the dev machine and each CI runner (spike S-3)
- **WHEN** the budgets are set in `scripts/perf.sh` and the CI matrix
- **THEN** each budget sits above its measured median with documented headroom, and the dedicated perf leg reports it without gating on it

#### Scenario: A regression trips the budget
- **GIVEN** a change that materially regresses startup, its floor more than the margin above the previous release's floor measured in the same job
- **WHEN** the verification gate runs the dedicated perf leg
- **THEN** the gate fails, naming both floors, both medians and the margin

#### Scenario: Re-calibration is documented
- **GIVEN** a baseline shift (new hardware or a runner image change)
- **WHEN** the budgets or the margin are updated
- **THEN** the new measurements and the reason for the change are recorded beside the method they set

### Requirement: One target framework

Every project in the repository SHALL target `net11.0`, and no project SHALL multi-target: no
project file SHALL declare `TargetFrameworks`, and every `TargetFramework` a project declares SHALL
be `net11.0`. `Directory.Build.props` SHALL declare `net11.0` as the one framework every project
inherits. A published package SHALL carry a single `lib/net11.0` asset, and the `dotnet tool` package
SHALL carry a single `tools/net11.0` asset. Directories holding somebody else's project rather than a
project of this repository — an eval task under `eval/tasks/` and a spike record under
`docs/dev/spikes/` — are data and are exempt. A fixture under `tests/fixtures/` SHALL NOT be exempt:
a test that needs a multi-targeted input SHALL write that shape into a temporary copy at run time, so
no project file in the repository declares more than one target framework.

Reintroducing multi-targeting, or dropping `net11.0` for a published package, SHALL require its own
ADR and a deprecation window, never a silent target-framework bump.

#### Scenario: A clean build targets one framework

- **GIVEN** a clean checkout with the pinned SDK
- **WHEN** the solution builds
- **THEN** every project builds for `net11.0` and the build produces no second target framework

#### Scenario: A multi-targeting project fails the repository test

- **GIVEN** a project that declares `TargetFrameworks` or a `TargetFramework` other than `net11.0`
- **WHEN** the target-framework test runs
- **THEN** it fails and names the project and the framework it declares

#### Scenario: A fixture is checked like any other project

- **GIVEN** a fixture project under `tests/fixtures/` that declares `TargetFrameworks`
- **WHEN** the target-framework test runs
- **THEN** it checks the fixture and fails, naming the fixture and the frameworks it declares

#### Scenario: The packed contract carries one asset

- **GIVEN** a freshly packed `Lunate.Contracts` package
- **WHEN** its `lib/` entries are read
- **THEN** it carries `lib/net11.0` and no other framework's asset

### Requirement: Paired startup comparison

The dedicated perf leg SHALL measure the head and the newest published release's `osx-arm64` binary in the same job, on the same runner: each binary SHALL be measured with the same warmup and run count, the order SHALL be release, head, head, release, and each binary's floor SHALL be the fastest of its two measurements with its median reported beside it. The leg SHALL compare the two floors and SHALL fail only when the head's floor exceeds the release's floor by more than the margin. The method SHALL be written down where the gate is documented, not only in the job's prose.

#### Scenario: The order cancels a drifting machine
- **GIVEN** a machine that slows or speeds up over the four measurements
- **WHEN** the release and the head are measured in release, head, head, release order
- **THEN** each binary is measured once before and once after the other, and its floor is the faster of its two measurements

#### Scenario: A busy runner moves both measurements
- **GIVEN** a runner whose machine state inflates every measurement for the length of the job
- **WHEN** the release and the head are measured beside each other
- **THEN** both floors rise together, the head is within the margin of the release, and the leg passes even when both floors are over the absolute budget

#### Scenario: The measurement is reported in the run
- **GIVEN** a completed paired measurement
- **WHEN** the perf leg reports it
- **THEN** the job summary and a notice annotation carry the head's floor and median, the release's floor and median, the ratio, the margin and the absolute budget

#### Scenario: A reference that cannot be read fails closed
- **GIVEN** a release binary that cannot be fetched or a measurement whose JSON carries no timing
- **WHEN** the perf leg runs
- **THEN** the step fails naming what could not be read, and it never falls back to the absolute budget
