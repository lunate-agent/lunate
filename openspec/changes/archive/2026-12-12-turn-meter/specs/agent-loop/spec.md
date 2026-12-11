# Spec delta — turn-meter

## ADDED Requirements

### Requirement: Turn meter in the model request

When the model-context meter is enabled, the harness SHALL compose a turn meter before every model
call of a run and append it to that model request as context: the steps used (the run's completed
model calls), the steps remaining (the resolved step ceiling minus the steps used), the run's spend
in US dollars and the run's elapsed time. The meter SHALL be rendered from the configured text
template with those values, formatted with `CultureInfo.InvariantCulture`, so its bytes do not
depend on the machine culture. The rendered meter SHALL be one user-role context message appended
after the history: it SHALL NOT be appended to the history, mirrored into the session or recorded,
and the system message and every earlier message SHALL keep their bytes between two requests of one
run, so the prompt cache prefix does not move. The spend SHALL be the current run's priced spend
over the root run and its child runs; a run with any unpriced usage SHALL render `unpriced` rather
than a zero, and a positive spend below `$0.0001` SHALL render as `<$0.0001`.

The model-context layer SHALL be off by default, so with it off the request is byte-for-byte the
unmetered one and no meter message is appended. A separate TUI layer MAY be on while the model layer
is off: the harness SHALL still render the meter and hand it to the host's observer, without
appending it to the request. The template SHALL support the placeholders `{steps}`, `{max}`,
`{remaining}`, `{spend}` and `{elapsed}`; `{elapsed}` SHALL render whole seconds below one minute
(`45s`), minutes and two-digit seconds from one minute (`2m03s`) and hours plus two-digit minutes
from one hour (`1h02m`), all culture-invariantly.

#### Scenario: Every model call carries the meter

- **GIVEN** a harness with the model-context meter enabled, a step ceiling of 50 and a fake model client that calls one tool and then answers
- **WHEN** the run executes
- **THEN** the first request's last message is the rendered meter with 0 steps used and 50 remaining, and the second request's meter carries 1 step used and 49 remaining

#### Scenario: The meter leaves the prompt prefix untouched

- **GIVEN** a run whose second model request follows a tool result
- **WHEN** the two requests are compared
- **THEN** the system message and every history message are byte-identical between them, and only the trailing meter message differs

#### Scenario: The meter is transient

- **GIVEN** a run with a session attached and the model-context meter enabled
- **WHEN** the run ends and the session is read back
- **THEN** no session message entry carries the meter text, and the history holds no meter message

#### Scenario: A disabled model layer adds nothing

- **GIVEN** a harness with the model-context meter off
- **WHEN** a run executes
- **THEN** no request carries a meter message, so the request is byte-for-byte the unmetered one

#### Scenario: A footer-only meter observes without touching the request

- **GIVEN** a harness with the model-context layer off, the TUI layer on and an observer
- **WHEN** a run executes
- **THEN** the observer receives the rendered meter and no request carries a meter message

#### Scenario: Unpriced spend never reads as zero

- **GIVEN** a run whose model has no catalog pricing
- **WHEN** the meter renders
- **THEN** `{spend}` renders `unpriced`

#### Scenario: Tiny spend keeps the footer's money format

- **GIVEN** a run whose priced usage totals less than `$0.0001`
- **WHEN** the meter renders
- **THEN** `{spend}` renders `<$0.0001`

#### Scenario: The model's subagent usage counts in the spend

- **GIVEN** a run whose child (subagent) run reports priced usage and whose own call reports priced usage
- **WHEN** the meter renders
- **THEN** the spend is the sum of both records

#### Scenario: The meter renders culture-invariantly

- **GIVEN** a meter state with 3 steps used, 50 steps, `$1.25` spend and an elapsed time of 62 seconds
- **WHEN** the meter renders under a comma-decimal culture and under the invariant culture
- **THEN** both render `[meter] steps 3/50 · 47 left · $1.25 · 1m02s`

#### Scenario: Elapsed renders in seconds, minutes and hours

- **GIVEN** elapsed times of 45 seconds, 123 seconds and 3,720 seconds
- **WHEN** `{elapsed}` renders
- **THEN** it reads `45s`, `2m03s` and `1h02m`
