## MODIFIED Requirements

### Requirement: Budget enforcement in CI

CI SHALL fail when a performance budget is exceeded on a leg that enforces one, and SHALL fail when the dedicated perf leg's startup regression check fails. It SHALL run the gate self-tests so a broken budget or regression check is detected. The absolute startup budget SHALL be reported as information on the dedicated perf leg and SHALL NOT fail that step.

#### Scenario: Budget breach turns the gate red in CI
- **GIVEN** the CI matrix job runs `scripts/gate-tests.sh`
- **WHEN** the budget check is broken (a breach is not detected)
- **THEN** the job fails

## ADDED Requirements

### Requirement: Relative startup enforcement in CI

The dedicated perf job SHALL fetch the newest published release's binary, measure it beside the freshly published head, and fail the step only on a relative regression over the margin. The absolute startup budget SHALL be reported in the job summary and as a notice annotation and SHALL NOT fail the step. The gate self-tests SHALL pin the comparison, so a comparison that stops failing a regressed head is detected.

#### Scenario: A startup regression against the previous release reddens the perf job
- **GIVEN** a head whose startup floor is more than the margin above the previous release's floor measured in the same job
- **WHEN** the dedicated perf leg runs
- **THEN** the step fails and its error annotation names both floors, both medians and the margin

#### Scenario: An absolute budget miss alone does not redden the perf job
- **GIVEN** a head over the absolute budget whose floor is within the margin of the release measured beside it
- **WHEN** the dedicated perf leg runs
- **THEN** the step succeeds, and the summary and a notice annotation carry the budget beside both measurements

#### Scenario: A broken comparison is detected
- **GIVEN** the CI matrix job runs the gate self-tests
- **WHEN** the paired comparison stops failing a head that is over the margin
- **THEN** the job fails
