## ADDED Requirements

### Requirement: Failed-edit rate per arm

A summary SHALL report, per arm beside its step totals, the arm's failed-edit rate: the arm's failed
edit steps over its edit steps. An edit step SHALL be a step that issued an `edit` or `write` call, so
the count equals the arm's `edit` phase step count; a failed edit step SHALL be an edit step every
`edit`/`write` call of which returned an error, so a step that issued one failed and one successful
edit is an edit step but not a failed edit step. Both counts SHALL be read from the same run event
stream the phase split is read from — a `tool_call_result` whose error flag is set, matched to the
call its `tool_call_start` named — and the report SHALL print the failed and total edit steps with
their percentage to one decimal place. An arm whose rows carry no edit-step counts — a
mini-swe-agent arm, whose harness records no such stream — SHALL report the rate as unknown, never
as zero and never as a percentage.

#### Scenario: The report prints each Lunate arm's failed-edit rate

- **GIVEN** an arm whose trajectory holds four edit steps, one of which returned an error
- **WHEN** the orchestrator summarizes the arm
- **THEN** the summary records four edit steps and one failed edit step, and the report prints
  `1/4 (25.0%)` beside the arm's step totals

#### Scenario: A step with a failed and a successful edit is not a failed edit step

- **GIVEN** a step that issued two `edit` calls, one refused and one applied
- **WHEN** the trajectory's totals are read
- **THEN** the step counts as an edit step and not as a failed edit step

#### Scenario: An arm without a stream reports the rate as unknown

- **GIVEN** a mini-swe-agent arm whose rows carry no edit-step counts
- **WHEN** the orchestrator summarizes the arm
- **THEN** its failed-edit rate is reported as unknown, not as zero

### Requirement: The instance evidence records the tool's build

The adapter SHALL record the identity of the Lunate build each instance ran: the text that binary
prints for `--version`, which carries the commit it was published from, written into the instance's
artifact directory as `lunate-version.txt` and into that instance's entry in the run's `run.json` as
`lunateVersion`, so a run's numbers can be traced to the build that produced them. The version probe
SHALL run before the agent does and SHALL NOT abort the instance when it prints nothing: a binary that
yields no version leaves the record absent rather than failing a completed run.

#### Scenario: An instance records the version of the binary it ran

- **GIVEN** a published `linux-x64` binary that prints `0.9.0+<commit>` for `--version`
- **WHEN** the adapter runs an instance with it
- **THEN** the instance directory carries that string in `lunate-version.txt` and the run's instance
  entry records it as `lunateVersion`

#### Scenario: A binary without a version does not fail the instance

- **GIVEN** a binary whose `--version` prints nothing
- **WHEN** the adapter runs an instance with it
- **THEN** the instance completes and its `lunateVersion` record is absent
