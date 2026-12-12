# doctor Specification

## Purpose
The `lunate doctor` command: one offline report of the install channel, config and state paths, resolved provider and credential, container engines, terminal capabilities and last update-check result that a bug report needs, with a pasteable JSON form and no secret values.

## Requirements

### Requirement: The doctor report

`lunate doctor [--json]` SHALL print one report with the product version, the operating system and
architecture, the install channel, the config path and the state path with whether each exists, the
home the CLI bound and whether `LUNATE_HOME` supplied it, the resolved provider and model, the
resolved provider credential's presence, container-engine availability, the resolved bash guard's
state including the notice a run would print, the names of the tools a print run is offered, terminal
capabilities, and the last update-check result. It SHALL accept only the optional `--json` flag; any
other argument SHALL be a usage error with exit code 2.

The bash guard SHALL be resolved the way a session resolves it: from the `bashGuard` setting, the
guard's own targets, the resolved shell and the working directory, through the guard's one mechanism
probe. When the setting is off it SHALL read `none`/`not run`/`disabled` and no probe SHALL run. The
tool list SHALL be the built-in print-path set: the four tools a print run offers — `read`, `write`,
`edit` and `bash` — and nothing else. A configured name the print mode withholds — an enabled
`tools.extra` name (`grep`, `find`, `ls` or `semantic_search`), `generate_image` when `usages.image` is
bound, and `decide` when `decisions.tool` is on — SHALL be reported as not offered with the mode's
reason, never as offered. A configured `semantic_search` whose usage does not resolve here SHALL be
reported with the run's own reason instead, because the run refuses the startup before the mode
withholds the tool: a missing or unbindable `usages.embeddings` profile, or its usage credential being
unavailable, SHALL be named. A not-offered entry SHALL NOT make the report unhealthy.
Extension- and MCP-provided tools are composed only when a run starts and SHALL NOT be listed.

#### Scenario: One command prints the facts a bug report needs

- **GIVEN** an installed Lunate with a `settings.json` and an update-check cache
- **WHEN** `lunate doctor` runs
- **THEN** stdout carries the version, OS and architecture, install channel, both paths with their
  existence, the bound home, the provider and model, credential presence, container-engine
  availability, the bash guard's mechanism and probe, the tool names, terminal capabilities and the
  cached update-check answer, one fact per line
- **AND** the command exits 0

#### Scenario: An unavailable guard reports the notice a run prints

- **GIVEN** a Linux container without `bwrap` and without `setpriv`
- **WHEN** `lunate doctor` runs
- **THEN** the guard reads mechanism `none` with probe `not run` and a notice that begins
  `the bash guard is unavailable: bubblewrap was not found` and ends `this command runs unconfined`
- **AND** the notice appears in the report exactly as the run's own startup notice would print it

#### Scenario: A wrapped guard names its mechanism

- **GIVEN** a Linux machine where the `bwrap` probe succeeds
- **WHEN** `lunate doctor` runs
- **THEN** the guard reads mechanism `bwrap` with probe `success` and no notice

#### Scenario: A disabled guard is not probed

- **GIVEN** a `settings.json` with `"bashGuard": false`
- **WHEN** `lunate doctor` runs
- **THEN** the guard reads `none`, `not run` and `disabled`, and no mechanism probe runs

#### Scenario: The tools a print run is offered are named

- **GIVEN** a settings file with `tools.extra` naming `grep` and `semantic_search` and
  `usages.embeddings` bound to an embeddings profile that resolves
- **WHEN** `lunate doctor` runs
- **THEN** the tool list is exactly `read`, `write`, `edit` and `bash`
- **AND** it carries none of `ask_user`, `todo`, `web_search`, `web_fetch`, `grep` or
  `semantic_search`
- **AND** a `tools not offered:` line names `grep` and `semantic_search` — with the print mode's
  reason, naming the four tools a print run offers, when their usage resolves here, and with the
  run's own reason otherwise
- **AND** the list carries no description, argument schema or tool result

#### Scenario: A configured tool the run cannot register is reported not offered

- **GIVEN** a settings file with `tools.extra` naming `semantic_search` and no `usages.embeddings`
  profile
- **WHEN** `lunate doctor` runs
- **THEN** the tool list does not carry `semantic_search`
- **AND** a `tools not offered:` line names `semantic_search` with the reason the run gives, naming
  `usages.embeddings`
- **AND** the command exits 0 and the report stays healthy

#### Scenario: A configured tool whose usage credential is unset is reported not offered

- **GIVEN** a settings file with `tools.extra` naming `semantic_search` and `usages.embeddings`
  bound to a profile that resolves, and an `env:` credential variable that is not set
- **WHEN** `lunate doctor` runs
- **THEN** the tool list does not carry `semantic_search`
- **AND** a `tools not offered:` line names `semantic_search` with the reason the run gives, naming
  the unset variable
- **AND** the command exits 0 and the report stays healthy

#### Scenario: A configured decide tool is reported not offered

- **GIVEN** a settings file with `decisions.tool` on and a decision profile that resolves
- **WHEN** `lunate doctor` runs
- **THEN** the tool list is exactly `read`, `write`, `edit` and `bash`
- **AND** a `tools not offered:` line names `decide` with the print mode's reason

#### Scenario: An unknown argument is a usage error

- **WHEN** `lunate doctor --verbose` runs
- **THEN** the command prints the usage line and exits 2

### Requirement: Doctor is offline and never prints a secret

`lunate doctor` SHALL make no network request and SHALL start no container engine, MCP server or
extension host. It SHALL NOT print any API key, token, stored credential value or provider header
value: a credential SHALL be reported only as `present` or `absent`, with an environment variable
name or `stored` as the source when present. Reading the settings, the provider store, the model
catalog and the update-check cache, listing `PATH` for container engines and the bash guard's one
local mechanism probe SHALL be the only external facts it reads. A tool's usage SHALL be resolved the
way the run resolves it — profile, provider entry and catalog model, then the usage's declared
requirement and the availability of the credential its client needs — without building a client and
without making a request. The credential's availability SHALL be read from the reference the run
uses, and its value SHALL NOT be printed or otherwise reported.

#### Scenario: A seeded key never appears

- **GIVEN** `auth.json` stores a key whose value is `sk-doctor-secret` under the resolved provider
- **WHEN** `lunate doctor` and `lunate doctor --json` run
- **THEN** neither output contains `sk-doctor-secret`
- **AND** the credential reads `present`

#### Scenario: No network is used

- **GIVEN** a machine with no network access and an update-check cache on disk
- **WHEN** `lunate doctor` runs
- **THEN** it prints the cache's last result and succeeds without attempting a release request

#### Scenario: The guard probe runs locally and once

- **GIVEN** a guard probe that records every mechanism run
- **WHEN** `lunate doctor` runs with the guard enabled
- **THEN** the probe is run once and its result is the reported probe state
- **AND** `lunate doctor --json` does not read the environment or a provider to report it

### Requirement: Required paths decide the exit code

`lunate doctor` SHALL treat the state root and the config file (`settings.json` in that root) as
required paths. It SHALL exit 0 when both exist and the settings file reads, and exit 1 when either
is missing or the settings file cannot be read. A missing optional fact — a container engine, an
update-check cache, a resolved model — SHALL NOT by itself change the exit code. A disabled or
unavailable bash guard, an empty or partial tool list and a home bound by the default profile SHALL
likewise be reported values only and SHALL NOT by themselves change the exit code.

#### Scenario: Both required paths exist

- **GIVEN** a state root that exists and a readable `settings.json`
- **WHEN** `lunate doctor` runs
- **THEN** every required path reads present and the command exits 0

#### Scenario: A required path is missing

- **GIVEN** a state root or `settings.json` that does not exist
- **WHEN** `lunate doctor` runs
- **THEN** the report names the missing path and the command exits 1

#### Scenario: An unreadable settings file is unhealthy

- **GIVEN** a `settings.json` that exists but fails to load
- **WHEN** `lunate doctor` runs
- **THEN** the report carries the load error as a problem and the command exits 1

#### Scenario: An unavailable guard stays healthy

- **GIVEN** a state root and `settings.json` that both exist, and a guard whose mechanism probe fails
- **WHEN** `lunate doctor` runs
- **THEN** the guard reports its notice and the command still exits 0 with no problem for it

### Requirement: The install channel is named

`lunate doctor` SHALL classify the running binary as `dotnet tool`, `self-contained`, `Homebrew` or
`Scoop` from the executable path, and SHALL fall back to `self-contained` when no channel marker
matches. A framework-dependent tool path under `.dotnet/tools` SHALL read `dotnet tool`; a Homebrew
`Cellar/lunate` path SHALL read `Homebrew`; a Scoop `scoop/apps/lunate` path SHALL read `Scoop`.

#### Scenario: A tool install is named

- **GIVEN** the process path is under `~/.dotnet/tools`
- **WHEN** `lunate doctor` runs
- **THEN** the install channel reads `dotnet tool`

#### Scenario: An unpacked release archive is self-contained

- **GIVEN** the process path is `~/.local/bin/lunate`
- **WHEN** `lunate doctor` runs
- **THEN** the install channel reads `self-contained`

### Requirement: The JSON report is pasteable

`lunate doctor --json` SHALL print one JSON object and nothing else on stdout. It SHALL carry
`version`, `os`, `architecture`, `installChannel`, `config` (`path`, `exists`), `state` (`path`,
`exists`), `home` (`path`, `variable`), `provider`, `model`, `credential` (`state`, `source`),
`containerEngines` (`docker`, `podman`, `selected`), `bashGuard` (`enabled`, `mechanism`, `probe`,
`notice`), `tools` (an array of names), `toolsNotOffered` (an array of `name` and `reason` objects for
the configured tools this environment cannot register), `terminal` (`interactive`, `color`,
`unicode`, `term`, `columns`), `updateCheck` (`checkedAt`, `latestVersion`, `changelogUrl`,
`fresh`), `healthy` and `problems`. The exit code SHALL be the same as the human report's.

#### Scenario: The JSON carries the same facts and the health

- **GIVEN** a healthy install
- **WHEN** `lunate doctor --json` runs
- **THEN** the single stdout object contains every documented field
- **AND** `healthy` is true, `problems` is empty and the command exits 0

#### Scenario: The run-environment fields are in the JSON

- **GIVEN** a settings file that binds `LUNATE_HOME` and enables `grep`
- **WHEN** `lunate doctor --json` runs
- **THEN** `home.variable` is `LUNATE_HOME`, `bashGuard` carries `enabled`, `mechanism`, `probe` and
  `notice`, and `tools` contains `grep`
- **AND** `toolsNotOffered` is an empty array
- **AND** a default home reports `home.variable` as null

#### Scenario: A tool the run cannot register is a JSON entry

- **GIVEN** a settings file with `tools.extra` naming `semantic_search` and no `usages.embeddings`
  profile
- **WHEN** `lunate doctor --json` runs
- **THEN** `tools` does not contain `semantic_search`
- **AND** `toolsNotOffered` holds one object whose `name` is `semantic_search` and whose `reason`
  names `usages.embeddings`
- **AND** `healthy` is true and the command exits 0

#### Scenario: No update check has run

- **GIVEN** no update-check cache
- **WHEN** `lunate doctor --json` runs
- **THEN** `updateCheck.checkedAt`, `updateCheck.latestVersion` and `updateCheck.changelogUrl` are
  null and `updateCheck.fresh` is false
