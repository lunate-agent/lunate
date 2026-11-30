## MODIFIED Requirements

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

## ADDED Requirements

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
