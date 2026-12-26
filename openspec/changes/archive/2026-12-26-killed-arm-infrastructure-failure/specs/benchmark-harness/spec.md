## ADDED Requirements

### Requirement: An arm killed mid-run by a signal is an infrastructure failure

An instance whose run exited by signal — an exit code of `128 + signal`, such as 137 for SIGKILL or
143 for SIGTERM — with no `exit-code` file and no patch SHALL be classified as an infrastructure
failure with kind `killed`, not as an unresolved arm result. Its `infraFailure` SHALL name the
signal both by its number and its conventional name (`SIGKILL` for 9, `SIGTERM` for 15, and so
on), and its failure text SHALL name the signal rather than leaving a bare exit code. One
classification function SHALL decide the signal-kill rule for every path — the adapter's instance
record, the orchestrator's row reader, the summary fallback, the baseline arm and the FreeHand
arm — and the adapter's `run.json` SHALL record the same classification and whether the
`exit-code` file was present.

An instance that wrote an `exit-code` file SHALL NOT be classified as signal-killed, even when the
file records a failing code or the process returned a signal-shaped code: the arm answered. An
instance that produced a patch SHALL NOT be classified as signal-killed. A provider billing or
auth wall, a provider rejection, a recorded terminal event and a started session SHALL keep their
existing classification. #1205's zero-step rule SHALL continue to hold alongside this one: a
zero-step instance that never started a session, with no signal exit, remains a `no_session`
infrastructure failure rather than an unresolved arm result.

The arm and run summaries SHALL count a signal-killed row apart from resolved and unresolved,
SHALL exclude it from the arm's resolved count and per-resolve ratios, and SHALL name it and its
signal in `infrastructureFailures` and `summary.md`. The merged `summary.json` SHALL carry
`failed: true` and `complete: false` and a run holding a signal-killed instance SHALL exit
nonzero. The paired print-overlay gate SHALL refuse a set that holds a signal-killed instance:
the pair's verdict SHALL be `incomplete`, `passed` SHALL be null, its gained and lost lists SHALL
be empty, and the gate section SHALL name the missing instance and the arm that held it rather
than reporting a delta.

#### Scenario: A signal-killed arm is counted apart from unresolved

- **GIVEN** an arm whose rows include one resolved instance, one unresolved instance and one
  instance whose run exited 137 with no `exit-code` file and no patch — the recorded shape of the
  `framed-minimal` and `off-fresh` smoke arms
- **WHEN** the orchestrator reads the row, summarizes the arm and renders the report
- **THEN** the row carries an infrastructure failure of kind `killed` naming `SIGKILL`, the arm
  reports one resolved, one unresolved and one infrastructure failure, its
  `infrastructureFailures` names the instance and signal, and its resolved count excludes it

#### Scenario: An arm that wrote an exit-code file answered

- **GIVEN** an instance whose run exited with a failing code and wrote an `exit-code` file, with
  no patch
- **WHEN** the adapter records and the orchestrator classifies the instance
- **THEN** it is not classified as signal-killed and remains an ordinary arm failure rather than
  an infrastructure failure

#### Scenario: A signal exit with a patch is not signal-killed

- **GIVEN** an instance whose run exited by signal but produced a patch
- **WHEN** the orchestrator classifies the instance
- **THEN** it is not classified as signal-killed

#### Scenario: The gate refuses a set holding a signal-killed arm

- **GIVEN** a paired overlay-on and overlay-off arm where one instance in the set was killed by a
  signal mid-run
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the pair's verdict is `incomplete`, `passed` is null, no gain or loss is reported, and
  the gate section names the missing instance and the arm that held it

#### Scenario: The zero-step no-session rule still holds beside the signal rule

- **GIVEN** an arm with a zero-step instance that never started a session and exited without a
  signal, beside an instance killed by a signal mid-run
- **WHEN** the orchestrator summarizes the arm
- **THEN** the zero-step instance is classified as `no_session` and the killed instance as
  `killed`, both are counted apart from resolved and unresolved, and neither is an ordinary arm
  result
