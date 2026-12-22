## ADDED Requirements

### Requirement: An instance with no session is an infrastructure failure

An instance that ends with no session — its run never started: no `run_started` event, no model
call and no terminal event recording a run error or limit — SHALL be classified as an
infrastructure failure with kind `no_session`, not as an arm result. One classification function
SHALL decide no-session for every path — the summary fallback, the run's row classifier and the
baseline arm — and no path SHALL keep its own rule. A recorded terminal event or a completed
baseline run SHALL never be classified as no-session. Its instance row SHALL carry that
`infraFailure`, its failure text SHALL name the missing session rather than `exit 1` or
`empty patch`, and the adapter's `run.json` SHALL record the same classification. A baseline
instance whose trajectory records zero model calls and no completed run SHALL be classified the
same way. An instance whose own stream records a terminal `run_error` or limit event SHALL keep
its existing classification, so a rate limit or budget stop is not read as a no-session host
failure.

The arm and run summaries SHALL count infrastructure failures apart from resolved and unresolved:
each arm SHALL carry `resolved`, `unresolved` and an `infrastructureFailureCount` plus the named
`infrastructureFailures` list, SHALL exclude every infrastructure-failure row from its resolved
count, and SHALL keep the instance in its attempted count because a row was written for it. The
merged `summary.json` SHALL carry the same named list and `complete: false` with `failed: true`
when any instance is an infrastructure failure; the rendered `summary.md` SHALL print the count
and names of the failed instances and state that the run is incomplete. A run holding an
infrastructure failure SHALL exit nonzero, so its host-side hold is not released as finished while
its set is incomplete.

The paired overlay gate SHALL refuse a set that holds an infrastructure failure: when either arm's
rows carry an infrastructure failure, the pair SHALL have verdict `incomplete`, `passed` SHALL be
null, its gained and lost lists SHALL be empty rather than reporting a delta, and the gate section
SHALL name the missing instances and the arm that held each.

#### Scenario: A no-session instance is counted apart and excluded from resolved

- **GIVEN** an arm whose rows include one resolved instance, one unresolved instance and one row
  read from an instance with no session and zero steps
- **WHEN** the orchestrator reads the row, summarizes the arm and renders the report
- **THEN** the row carries the `no_session` infrastructure failure, the arm reports one resolved,
  one unresolved and one infrastructure failure, its `infrastructureFailures` names the no-session
  instance, its resolved count excludes it, and `summary.md` names it

#### Scenario: A started session is not a no-session failure

- **GIVEN** an instance whose trajectory records `run_started` and no model call or terminal event
- **WHEN** the orchestrator records and summarizes the instance
- **THEN** it is not classified as `no_session` and remains an unresolved arm result

#### Scenario: A completed baseline run is not a no-session failure

- **GIVEN** a baseline instance whose run completed with zero model calls and an empty patch
- **WHEN** the baseline arm records and summarizes the instance
- **THEN** it is not classified as `no_session` and remains an arm result

#### Scenario: A recorded race limit is not a no-session failure

- **GIVEN** an instance whose trajectory records `run_started` and a terminal `run_error` carrying
  `HTTP 429` with no usage record
- **WHEN** the orchestrator records the instance
- **THEN** it is not classified as `no_session` and keeps its existing failure classification

#### Scenario: A run holding an infrastructure failure reports incomplete

- **GIVEN** a run whose arm set holds a no-session infrastructure failure
- **WHEN** the orchestrator finishes and writes the summary
- **THEN** the arm file and merged `summary.json` carry `failed: true` and `complete: false`, the
  run exits nonzero, and `summary.md` says the run is incomplete and names the instance

#### Scenario: The gate refuses a set holding an infrastructure failure

- **GIVEN** a paired overlay-on and overlay-off arm where an instance in the set ended with no
  session
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the pair's verdict is `incomplete`, `passed` is null, no gain or loss is reported, and
  the gate section names the missing instance and the arm that held it

### Requirement: A stale container name stops the run before it starts

Before the first sample instance of a run with a Lunate arm starts, the orchestrator SHALL check
the container name each Lunate arm and instance will use against the container engine. A container
that already exists under that name SHALL be reported as a stale container naming the container
name, its container id, the arm and the instance, and SHALL stop the run nonzero before any sample
instance starts or any image is pulled for an instance. A missing container SHALL pass the check.
The check SHALL write its record under `preflight/containers/` in the run tree, naming each checked
instance and container name and the stale container id when found. A container engine error that
does not say the named container is absent SHALL stop the run with the engine's own output rather
than letting the sample fail instance by instance.

#### Scenario: A stale container name is reported with its id before the run starts

- **GIVEN** an engine holding a container named for an arm and an instance under the name the run
  will use, with a known container id
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** it exits nonzero without starting an instance, and its output names the stale container
  name, the container id, the arm and the instance

#### Scenario: A clean host passes the container pre-flight

- **GIVEN** an engine where every computed container name is absent
- **WHEN** the orchestrator runs the container pre-flight
- **THEN** it records every checked instance as clear and starts the sample's first instance

## MODIFIED Requirements

### Requirement: A provider billing or auth wall stops the run

An instance whose own evidence — a `run_error` event in its trajectory or the run's
`lunate: Run failed:` stderr line — records an `HTTP 401`, an `HTTP 402` or the provider's own
quota message SHALL be recorded as an infrastructure failure: `billing` for 402 and quota messages,
`auth` for 401. Its row SHALL carry that failure instead of `exit 1` or `empty patch`, so it cannot
read as an instance that produced no patch. The orchestrator SHALL stop the arm after the instance
in flight: instances already running finish and are recorded and no further instance starts, so the
remaining instances leave no rows rather than 0-step rows. The arm SHALL be marked failed with the
infrastructure failure and, being short of the sample, SHALL still record its attempted and sample
counts, and the run SHALL exit nonzero. `summary.json` SHALL carry the failure at the top level as
`infraFailure` with `kind`, `status`, `message` and `remaining` — the provider's remaining balance
the pre-flight read, or null when none was read — and `summary.md` SHALL print it, so the run cannot
read as a model that resolved nothing. The adapter SHALL record the same classification on the
instance it ran and SHALL stop its own selection after one. A failure that is not a provider
billing or auth wall and is not a no-session instance under "An instance with no session is an
infrastructure failure" SHALL keep its current classification.

#### Scenario: A stubbed 402 on the first instance stops the run

- **GIVEN** a three-instance sample whose first instance records `Run failed: HTTP 402` and a
  provider that states credits remaining
- **WHEN** the orchestrator runs the arm
- **THEN** it starts only that instance, exits nonzero, and records the arm as failed with the
  billing failure

#### Scenario: The remaining instances leave no rows

- **GIVEN** the same run after its first instance hit the 402
- **WHEN** the orchestrator finishes the arm
- **THEN** the second and third instances are not started and appear as no rows at all, not as
  0-step rows

#### Scenario: The summary and the report name the infrastructure failure

- **GIVEN** an arm stopped by the 402 and the balance the pre-flight read
- **WHEN** the summary is written
- **THEN** `summary.json` carries a top-level `infraFailure` with `kind: "billing"`, `status: 402`,
  the provider's message and `remaining`, and `summary.md` prints the same failure

#### Scenario: A 401 is recorded as authentication

- **GIVEN** an instance whose run error records `HTTP 401` for its provider credential
- **WHEN** the orchestrator records the instance
- **THEN** the failure's kind is `auth` and its status is 401, and the run stops as it does for a
  billing wall

#### Scenario: A limited or refused request is not a billing wall

- **GIVEN** an instance whose run error records a rate limit or a model error rather than a
  billing or auth wall
- **WHEN** the orchestrator records the instance
- **THEN** the failure keeps its existing classification and starts no infrastructure stop

### Requirement: Per-phase report

The summary of a run SHALL report each arm's token lanes and split that arm's steps into the four
phases the `-p` overlay's workflow is measured on — `explore`, `edit`, `verify` and `after-fix` —
with each phase's step count and token lanes, and the four step counts SHALL add up to the arm's
step count. A step SHALL be one model call, and the phase split SHALL be read from the run's own
event stream rather than from a second model call or a live service: a step that issued `edit` or
`write` is `edit`, a step that ran a test command after the run's first edit is `verify`, the steps
before that first edit are `explore` — a test run there reproduces the issue rather than verifying
it — and the steps left after it are `after-fix`. An arm whose rows carry no such stream, or no
token lanes, SHALL report the phase split and the token lanes as unknown, never as zero.

A summary SHALL report the paired overlay gate when two of the run's arms share a model and a tier
and differ only in `printOverlay`: the on arm's and the off arm's resolved counts, the instances the
on arm resolved and the off arm did not (gains), the instances the off arm resolved and the on arm
did not (losses), and the pair's verdict against ADR-0048 decision 6 — at least three gains with no
more than one loss. Only the instances both arms ran SHALL be compared, and a pair with a short or
failed arm, or whose set holds an infrastructure failure, SHALL have no verdict rather than a
passing or a failing one; a set holding an infrastructure failure SHALL name its missing instances
instead of reporting a delta. When the definition names a `reference`, the summary SHALL print that
line's name and its resolved, attempt, step and per-phase step counts in the gate section beside
the arms, so the comparison is read against the reference line the card names rather than as if the
off arm were the base.

#### Scenario: The report splits each arm's steps and tokens by phase

- **GIVEN** a trajectory that reads, runs the failing test, edits and then verifies, and one that
  keeps reading after its edit
- **WHEN** the orchestrator summarizes the arm
- **THEN** each step lands in exactly one of `explore`, `edit`, `verify` and `after-fix`, the four
  step counts add up to the arm's `steps`, and the report prints the arm's token lanes and its
  per-phase steps and token lanes

#### Scenario: The gate counts gains and losses against the unframed arm

- **GIVEN** a run whose arms pair an overlay-on arm with the off arm of the same model and tier over
  the same instances
- **WHEN** the orchestrator renders the summary
- **THEN** the gate section names the model, both arms, their resolved counts, the instances gained
  and lost, and each pair's verdict, and the definition's `reference` line is printed beside them

#### Scenario: A short arm leaves the gate without a verdict

- **GIVEN** a paired on and off arm where one attempted fewer instances than the run's sample
- **WHEN** the orchestrator renders the summary
- **THEN** the pair's verdict is `incomplete` and the report says the gate has no verdict, never
  that it passed or failed

#### Scenario: An arm without a token or phase stream reports them as unknown

- **GIVEN** a mini-swe-agent arm whose rows carry no token lanes and no step stream
- **WHEN** the orchestrator summarizes the arm
- **THEN** its token lanes and its phase split are reported as unknown, not as zero
