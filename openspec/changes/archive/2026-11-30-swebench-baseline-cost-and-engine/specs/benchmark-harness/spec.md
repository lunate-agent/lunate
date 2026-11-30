## ADDED Requirements

### Requirement: The baseline arm is priced for the provider it runs as

The pinned baseline arm SHALL run its model under a provider alias that the installed LiteLLM bills
from its price map instead of from a provider-stated `usage.cost`, and
`eval/swebench/litellm-models.json` SHALL price that alias under the same provider key, at the same
per-token rates the Lunate arms' catalog charges for that model, so the three arms' spend and cost
per resolved instance are comparable. An alias whose provider states the plan's zero charge SHALL NOT
be used: mini-swe-agent raises on a non-positive call cost and aborts the instance, which leaves the
arm short of the sample. The baseline arm SHALL forward the credential variable that provider reads
as well as the OpenAI-shaped one, and SHALL run mini-swe-agent on the container engine the run names
(`--docker`) through `MSWEA_DOCKER_EXECUTABLE`, because mini-swe-agent shells out to a container CLI
itself. The command that documents the run SHALL state the `docker` command the baseline arm needs on
a host whose engine is podman: the `MSWEA_DOCKER_EXECUTABLE` route where the installed mini-swe-agent
honours it, and a `docker`→`podman` shim on `PATH` otherwise.

#### Scenario: The baseline's per-instance cost is positive

- **GIVEN** the pinned run definition and the pinned price registry
- **WHEN** the baseline arm prices an instance whose provider states a zero `usage.cost`
- **THEN** the price comes from the registry under the alias's own provider key, is positive, and
  the arm continues to the next instance instead of aborting

#### Scenario: The baseline is priced like the Lunate arms

- **GIVEN** the baseline arm's model id and the Lunate arms' catalog
- **WHEN** a reader compares the registry's price for that model with the catalog's price
- **THEN** the per-token input, output and cache-read rates are equal, so the arms' spend and cost
  per resolved instance are comparable

#### Scenario: The baseline runs on the run's own container engine

- **GIVEN** a run started with `--docker podman` on a host with no `docker` command
- **WHEN** the baseline arm starts an instance
- **THEN** mini-swe-agent is given `MSWEA_DOCKER_EXECUTABLE=podman`, and the run's instructions
  state the `docker` shim a mini-swe-agent that ignores that variable still needs

#### Scenario: A complete baseline arm is the whole sample

- **GIVEN** a baseline arm whose instances are all priced positively
- **WHEN** the orchestrator runs the pinned sample
- **THEN** the arm attempted every selected instance, its official reports aggregate to the sample
  size, and the run exits 0
