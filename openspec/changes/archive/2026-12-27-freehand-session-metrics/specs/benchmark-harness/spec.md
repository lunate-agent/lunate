## MODIFIED Requirements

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
SHALL be read from `.state/meta.json`. The harness SHALL read FreeHand's own session meta and
`log/stderr.log` into the instance row it keeps for every arm: FreeHand turns become `steps`,
FreeHand's cumulative input and output token totals become `inputTokens` and `outputTokens`, and
the arm's positive `cost_usd` becomes `spendUsd` with the log's reported cost as fallback. A field
the arm's session cannot report SHALL stay null rather than become zero, and fields FreeHand does
not have SHALL stay their existing null or zero values. A resolved FreeHand row carrying its own
turns and tokens SHALL NOT be classified as `no_session` and SHALL contribute its steps to the
arm's steps-per-resolved figure. A run whose `meta.json` is missing and a session whose own
evidence reports zero turns SHALL be classified as an infrastructure failure (`no_session`) rather
than a failed instance through the shared no-session classifier, so the zero-step rule is not
weakened; a FreeHand row killed by a signal with no `exit-code` file and no patch SHALL remain a
`killed` infrastructure failure even when its session carries partial statistics. The arm's stop
reasons SHALL map onto harness statuses: a reply without a tool call (`done`) is a completed run,
while `max_turns`, `max_cost_usd`, `context_full` and `error` are failures with their reason
preserved. A FreeHand model call the provider rejects for a missing session header — carrying the
provider's HTTP 400 `MissingSessionID` error in the arm's own meta or stderr evidence — SHALL be
classified as an infrastructure failure with kind `rejected`, naming the provider and its error,
not as an arm result. The arm SHALL price from `meta.json`'s `cost_usd` field, so no API-price
table entry is required for it.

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

#### Scenario: Recorded FreeHand rows carry their own turns, tokens and spend

- **GIVEN** two resolved FreeHand sessions with `meta.json` and `log/stderr.log` recording 9 and
  16 turns, their cumulative input and output tokens, and costs of `$0.0032` and `$0.0102`
- **WHEN** the harness records and summarizes the rows
- **THEN** each row carries `steps` 9 or 16, non-null `inputTokens` and `outputTokens` matching the
  arm's log, and its spend; neither row is a `no_session` or any other infrastructure failure, and
  each row's steps reach the arm's steps-per-resolved figure

#### Scenario: A genuinely empty FreeHand session is still no_session

- **GIVEN** a FreeHand session whose own meta and log report zero turns and no model session
- **WHEN** the harness records and summarizes the row
- **THEN** the row carries a `no_session` infrastructure failure and is not counted as a resolved
  or unresolved arm result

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

#### Scenario: A signal-killed FreeHand row stays infrastructure

- **GIVEN** a FreeHand row with a signal exit code, no `exit-code` file, no patch and session
  statistics from a partial run
- **WHEN** the harness records and summarizes the row
- **THEN** the row carries a `killed` infrastructure failure naming the signal, not a `no_session`
  or arm result, and the arm counts it apart from resolved and unresolved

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
- **THEN** the row's spend is that `cost_usd`, or the arm log's cost when meta carries none, and the
  pre-flight accepts the arm without an API-price table entry for it
