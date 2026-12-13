# Spec delta — eval-build-provenance

## ADDED Requirements

### Requirement: The instance evidence records the tool's build

The adapter SHALL record the identity of the Lunate build each instance ran: the text that binary
prints for `--version`, which carries the commit it was published from, written into the instance's
artifact directory as `lunate-version.txt` and into that instance's entry in the run's `run.json` as
`lunateVersion`, so a run's numbers can be traced to the build that produced them. The version probe
SHALL run before the agent does and SHALL NOT abort the instance when it prints nothing: a binary that
yields no version leaves the record absent rather than failing a completed run. `--version` prints the
version before the home it resolved, so the record SHALL be that output's first line.

#### Scenario: An instance records the version of the binary it ran

- **GIVEN** a published `linux-x64` binary that prints `0.9.0+<commit>` for `--version`
- **WHEN** the adapter runs an instance with it
- **THEN** the instance's generated script writes that output to `lunate-version.txt`, and the run's
  instance entry records its first line as `lunateVersion`

#### Scenario: A binary without a version does not fail the instance

- **GIVEN** a binary whose `--version` prints nothing
- **WHEN** the adapter runs an instance with it
- **THEN** the instance completes and its `lunateVersion` record is absent

### Requirement: The report names the build each arm ran

A summary SHALL record the head the run expected — the checkout's `HEAD` when the run started, or the
commit the run's `--expect-head` named — as `expectedHead`, and every instance row's recorded build as
`lunateVersion`. The rendered summary SHALL print, for every arm, the build its rows recorded, and
SHALL flag an arm whose recorded build names another commit than the expected head. An arm whose rows
recorded no build SHALL be reported as absent, never as a match: an arm's build SHALL be reported as
the expected head only when every row recorded a build and every recorded build names that head. A
build that names no commit SHALL NOT be counted as a match. A build that does not match the expected
head SHALL be flagged in the report and SHALL NOT by itself fail the run.

#### Scenario: The report prints each arm's recorded build

- **GIVEN** a run whose expected head is `abc1234` and whose Lunate arm recorded `0.9.0+abc1234` on
  every instance
- **WHEN** the summary is rendered
- **THEN** the arm's row in the report shows `0.9.0+abc1234` as the build it ran and does not flag it

#### Scenario: A build from another commit is flagged

- **GIVEN** a run whose expected head is `abc1234` and whose arm recorded `0.9.0+def5678`
- **WHEN** the summary is rendered
- **THEN** the arm's build is flagged as not the expected head, and the run's exit code is unaffected

#### Scenario: An absent build is reported as absent

- **GIVEN** an arm whose rows recorded no build — a binary that printed no version, or an arm of a
  harness that records none
- **WHEN** the summary is rendered
- **THEN** its build reads as absent, never as the expected head
