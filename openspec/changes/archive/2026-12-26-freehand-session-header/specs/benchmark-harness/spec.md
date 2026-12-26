## MODIFIED Requirements

### Requirement: A provider billing or auth wall stops the run

An instance whose own evidence — a `run_error` event in its trajectory or the run's
`lunate: Run failed:` stderr line — records an `HTTP 401`, an `HTTP 402` or the provider's own
quota message SHALL be recorded as an infrastructure failure: `billing` for 402 and quota messages,
`auth` for 401. An instance whose own evidence records a provider rejection of a model call for a
missing session header — an `HTTP 400` with the provider's `MissingSessionID` error or a missing
`x-opencode-session` message — SHALL be recorded as an infrastructure failure with kind `rejected`,
status 400 and a failure text naming the provider and its error, rather than an arm result. Its
row SHALL carry that failure instead of `exit 1` or `empty patch`, so it cannot read as an instance
that produced no patch. The orchestrator SHALL stop the arm after the instance in flight when a
billing or auth wall is hit: instances already running finish and are recorded and no further
instance starts, so the remaining instances leave no rows rather than 0-step rows. The arm SHALL be
marked failed with the infrastructure failure and, being short of the sample, SHALL still record
its attempted and sample counts, and the run SHALL exit nonzero. `summary.json` SHALL carry the
failure at the top level as `infraFailure` with `kind`, `status`, `message` and `remaining` — the
provider's remaining balance the pre-flight read, or null when none was read — and `summary.md`
SHALL print it, so the run cannot read as a model that resolved nothing. The adapter SHALL record
the same classification on the instance it ran and SHALL stop its own selection after one. A
failure that is not a provider billing or auth wall, a provider session-header rejection or a
no-session instance under "An instance with no session is an infrastructure failure" SHALL keep
its current classification.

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

#### Scenario: A provider rejection for a missing session header is infrastructure

- **GIVEN** an instance whose own evidence records the provider's HTTP 400 `MissingSessionID`
  rejection for a missing `x-opencode-session` header
- **WHEN** the orchestrator records the instance
- **THEN** the failure's kind is `rejected`, its status is 400, its text names the provider and its
  error, and it is not classified as an arm result

### Requirement: FreeHand is a second baseline arm

The SWE-bench harness SHALL run Microsoft FreeHand as a second external baseline tool beside
`mini-swe-agent`, on the same instances and models, through the opencode-go provider's
OpenAI-compatible surface, and only inside the eval container. The arm's committed config at
`eval/swebench/freehand.json` SHALL parse, pin FreeHand commit
`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), name `provider: "openai-chat"` and use the
same `api_base` mechanism the opencode-go provider uses. The harness SHALL stage FreeHand's
session-dir shape into the task container from that pinned commit and run it through the
container's launcher, never on the host. The staged runtime SHALL send the `x-opencode-session`
header the opencode-go endpoint requires on every model request, with a value derived from the
run's own identity rather than a hard-coded constant, configured without a manual step on the run
host and without modifying the cached pinned source. The patch SHALL be collected externally as a
`git diff` of the workdir, because FreeHand reports no patch of its own, and the per-instance result
SHALL be read from `.state/meta.json`. A run whose `meta.json` is missing SHALL be classified as an
infrastructure failure (`no_session`) rather than a failed instance. The arm's stop reasons SHALL
map onto harness statuses: a reply without a tool call (`done`) is a completed run, while
`max_turns`, `max_cost_usd`, `context_full` and `error` are failures with their reason preserved.
A FreeHand model call the provider rejects for a missing session header — carrying the provider's
HTTP 400 `MissingSessionID` error in the arm's own meta or stderr evidence — SHALL be classified
as an infrastructure failure with kind `rejected`, naming the provider and its error, not as an
arm result. The arm SHALL price from `meta.json`'s `cost_usd` field, so no API-price table entry
is required for it.

#### Scenario: The FreeHand config pins the commit and endpoint

- **GIVEN** the committed `eval/swebench/freehand.json`
- **WHEN** the harness parses it
- **THEN** it pins commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, names
  `provider: "openai-chat"`, and its `api_base` is the opencode-go OpenAI-compatible endpoint the
  run definition uses

#### Scenario: The FreeHand request carries the run's session header

- **GIVEN** a FreeHand arm staging a session for a run
- **WHEN** its staged runtime sends a model request to the OpenAI-compatible endpoint
- **THEN** the request carries an `x-opencode-session` header whose value is derived from the run
  id, arm and instance, differs across runs and instances, and is not a hard-coded constant

#### Scenario: The patch is a git diff of the workdir

- **GIVEN** a FreeHand instance whose `meta.json` carries no patch and whose workdir has a
  tracked edit
- **WHEN** the harness collects the instance's patch
- **THEN** the patch is the `git diff` of the workdir, the prediction carries that diff, and the
  arm does not rely on a patch reported by FreeHand

#### Scenario: A missing meta.json is an infrastructure failure

- **GIVEN** a FreeHand run whose `.state/meta.json` is missing
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `no_session` infrastructure failure, the arm counts it apart from
  resolved and unresolved, and it is not reported as an ordinary failed instance

#### Scenario: A provider rejection for a missing session is an infrastructure failure

- **GIVEN** FreeHand evidence replaying the provider's HTTP 400 `MissingSessionID` rejection for a
  missing `x-opencode-session` header
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `rejected` infrastructure failure with status 400 naming the provider
  and its error, the arm counts it apart from resolved and unresolved, and it is not an arm result

#### Scenario: Stop reasons map onto harness statuses

- **GIVEN** FreeHand `meta.json` results with status `done`, `max_turns`, `max_cost_usd`,
  `context_full` and `error`
- **WHEN** the harness maps each result onto its row status
- **THEN** `done` is a completed run and each other status is a failure whose reason preserves
  that status

#### Scenario: FreeHand runs only inside the eval container

- **GIVEN** a FreeHand arm starting an instance
- **WHEN** the harness launches it
- **THEN** the launcher is the container engine's `run` command with the session dir mounted into
  the task image, and FreeHand is never executed on the host

#### Scenario: The arm prices from meta.json cost_usd

- **GIVEN** a FreeHand `meta.json` carrying a positive `cost_usd`
- **WHEN** the harness records the instance's spend and runs the price pre-flight
- **THEN** the row's spend is that `cost_usd` and the pre-flight accepts the arm without an
  API-price table entry for it
