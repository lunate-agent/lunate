## MODIFIED Requirements

### Requirement: Relative startup enforcement in CI

The dedicated perf job SHALL fetch the newest published release's binary, measure it beside the freshly published head in the fixed order release, head, head, release, and fail the step only on a relative regression over the margin measured in both orders: the head SHALL be over the margin against the release pass measured before it AND over the margin against the release pass measured after it. A head over the margin in one order only SHALL NOT fail the step, because a machine that gets busier or quieter across the four passes moves one order and not the other, and reading that as the head's regression is what #1101 caught. The absolute startup budget SHALL be reported in the job summary and as a notice annotation and SHALL NOT fail the step. Every message SHALL name both order ratios beside the head's and the release's floored and median measurements, so a red and a pass that drifted are both read from the run. The gate self-tests SHALL pin the comparison, so a comparison that stops failing a regressed head is detected.

#### Scenario: A startup regression against the previous release reddens the perf job
- **GIVEN** a head whose startup floor is more than the margin above the release's floor in both measurement orders
- **WHEN** the dedicated perf leg runs
- **THEN** the step fails and its error annotation names both floors, both medians, both order ratios and the margin

#### Scenario: An absolute budget miss alone does not redden the perf job
- **GIVEN** a head over the absolute budget whose floor is within the margin of the release measured beside it in both orders
- **WHEN** the dedicated perf leg runs
- **THEN** the step succeeds, and the summary and a notice annotation carry the budget beside both measurements

#### Scenario: A machine that drifts across the four passes does not redden the perf job
- **GIVEN** a head over the margin against the release pass measured before it and within the margin of the release pass measured after it, with both binaries unchanged
- **WHEN** the dedicated perf leg runs
- **THEN** the step succeeds, and the summary and the notice annotation name both order ratios so the drift is on the record and is not read as the head's regression

#### Scenario: A broken comparison is detected
- **GIVEN** the CI matrix job runs the gate self-tests
- **WHEN** the paired comparison stops failing a head that is over the margin in both orders
- **THEN** the job fails
