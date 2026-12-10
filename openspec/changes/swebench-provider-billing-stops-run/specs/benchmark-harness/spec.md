## ADDED Requirements

### Requirement: Provider balance is checked before the sample spends

The orchestrator SHALL ask each provider its arms spend with for the provider's remaining
balance/quota before the first instance of the run and SHALL refuse to start when that remaining
amount is below the run's single cost cap. The run definition SHALL name the endpoints as data:
OpenRouter's `GET https://openrouter.ai/api/v1/credits` and opencode-go's
`GET https://opencode.ai/inference/go/v1/usage` (its rolling, weekly and monthly percent with
`resetsAt`). The refusal SHALL name the provider, the remaining amount and the cap — and the reset
time when the provider states one — and SHALL exit nonzero without starting an instance, writing an
instance row or writing a summary. A provider the definition names no endpoint for, or whose
credential variable is not in the environment, SHALL be recorded as unchecked with its reason
rather than assumed sufficient. An endpoint whose response cannot be read SHALL stop the run before
spend, naming the provider, the endpoint and the request's own error. A provider that states a
percentage quota instead of a balance SHALL be refused when no quota remains, and its record SHALL
state that the percentage cannot be compared with the dollar cap. The check SHALL write its record
under the run tree, SHALL perform its request before any instance starts, and SHALL be exercised
only through a local stub, never a live endpoint.

#### Scenario: A balance below the cap stops the run before any instance

- **GIVEN** a run with a `$3.00` cap whose provider states `$2.46` remaining
- **WHEN** the orchestrator checks the provider balance before its first instance
- **THEN** it exits nonzero, names the provider, `$2.46` and `$3.00`, and starts no instance and
  writes no instance row

#### Scenario: A balance at or above the cap starts the sample

- **GIVEN** a run with a `$3.00` cap whose provider states `$3.00` remaining
- **WHEN** the orchestrator checks the provider balance
- **THEN** it records the remaining amount against the cap and starts the sample's first instance

#### Scenario: The refusal names the reset time when the provider states one

- **GIVEN** a provider that states an exhausted quota with a `resetsAt` time
- **WHEN** the orchestrator refuses to start
- **THEN** the message carries the provider's reset time beside the remaining quota and the cap

#### Scenario: An unreadable balance stops the run before spend

- **GIVEN** a configured balance endpoint that answers with a transport error or a non-200 status
- **WHEN** the orchestrator checks the balance before its first instance
- **THEN** it exits nonzero, names the provider, the endpoint and the request's own error, and
  starts no instance

#### Scenario: A provider without a configured endpoint is recorded as unchecked

- **GIVEN** a run definition that names no balance endpoint for a provider
- **WHEN** the orchestrator prepares the run
- **THEN** it records the provider as unchecked with the reason, starts the sample, and the summary
  carries that record rather than a claim that the balance was verified

#### Scenario: An exhausted percentage quota stops the run

- **GIVEN** an opencode-go arm whose usage endpoint states no remaining rolling, weekly or monthly
  quota
- **WHEN** the orchestrator checks the balance
- **THEN** it refuses to start, naming the exhausted window, its reset time and the run's cap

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
billing or auth wall SHALL keep its current classification.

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
