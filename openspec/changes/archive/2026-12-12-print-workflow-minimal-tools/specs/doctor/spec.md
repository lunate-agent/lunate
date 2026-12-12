## MODIFIED Requirements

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
