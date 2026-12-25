# agent-config Specification

## Purpose
The agent's user-facing configuration: the settings file (default model, approval, output limits), the credential store for named API keys, and the model-discovery helper that drafts catalog entries for OpenAI-compatible endpoints. Environment variables override both files, so automation and local overrides work without editing state; secrets never appear in output or errors.

## Requirements

### Requirement: Settings file and precedence

The agent SHALL read user settings from `~/.lunate/settings.json` (`schemaVersion: 2`; schema 1
SHALL remain readable as the same settings without favourites): optional `model` (default model id),
`approval` (`ask` — default — non-read tools require approval; `auto-edit` — file writes and edits
are approved automatically, commands still require approval), `verify` (`block` — default; `warn`;
`off`), `output.toolResultLimit` (default 30,000 characters), `output.spillThresholdTokens` and
`output.readWindowLines` (both derived from the model's context window when unset, with the 2,000
floor at or below a 32,768-token window, one extra unit per 16 tokens above that baseline and a
16,000 cap; an explicit positive integer overrides in both directions, and an unknown or unmapped
window uses the 2,000 floor), and `startupHeader` (default
`true`; `false` suppresses the interactive welcome header). It SHALL also read optional `favorites`,
an ordered array of at most eight unique non-empty model ids, and optional `tools.extra`, an array of
optional search tool names
(`grep`, `find`, `ls`, `semantic_search`; default empty), where an unknown name or a name
colliding with a core tool SHALL be rejected with the accepted values. It SHALL also read `notify`, a
boolean that enables desktop notifications for long interactive turns (default `false`; the
`--notify` launch flag enables it for one run), and `notifyMinSeconds`, a non-negative integer
threshold in seconds (default 10; `0` removes the threshold). The value `yolo` SHALL be
rejected: it exists only as a per-run flag, never a saved setting. A missing file SHALL yield
defaults; a present file SHALL be validated with all problems collected into one actionable error.
Environment variables (`LUNATE_MODEL`, `LUNATE_APPROVAL`, `LUNATE_TOOL_OUTPUT_LIMIT`,
`LUNATE_TOOL_SPILL_THRESHOLD`, `LUNATE_TOOL_READ_WINDOW`, `LUNATE_STARTUP_HEADER`) SHALL override
their corresponding file values and SHALL be validated identically, with one documented alias: where the file takes a JSON boolean, the environment
variable also accepts `1` and `0` (case-insensitive) beside `true` and `false`, and a rejected value
SHALL name the accepted literals. `verify`, `notify` and `notifyMinSeconds` are settings-file values
without an environment-variable override. The resolved output settings SHALL govern tool-output truncation, spill admission and the read
window in the loop; a project settings file may lower either derived size relative to the user's
explicit value (or the 2,000 floor when the user set none), never raise it.

A settings write SHALL be read-modify-write over the existing JSON: unrelated keys and values SHALL
survive, favourites SHALL be validated through the same rules, and the replacement SHALL be atomic.
A failed write SHALL leave the old file intact. A write SHALL emit `schemaVersion: 2`.

#### Scenario: Missing file yields defaults

- **GIVEN** no settings file
- **WHEN** settings are resolved
- **THEN** the model is unset, approval is `ask`, `verify` is `block`, the tool result limit is
  30,000, favourites are empty, notifications are off and the threshold is 10 seconds

#### Scenario: Environment overrides the file

- **GIVEN** a settings file setting `approval` to `ask`
- **WHEN** `LUNATE_APPROVAL=auto-edit` is set and settings are resolved
- **THEN** the resolved approval is `auto-edit`

#### Scenario: Invalid file reports every problem once

- **GIVEN** a settings file with an unknown key and an out-of-range limit
- **WHEN** settings are resolved
- **THEN** one error names both problems and no partial settings are applied

#### Scenario: Yolo is not a saved setting

- **GIVEN** a settings file with `"approval": "yolo"`
- **WHEN** settings are resolved
- **THEN** one error says yolo is per-run only, and no partial settings are applied

#### Scenario: Missing file enables the startup header

- **GIVEN** no settings file and no environment override
- **WHEN** settings are resolved
- **THEN** the startup header is enabled

#### Scenario: Startup header disabled by file and by environment

- **GIVEN** a settings file setting `startupHeader` to `false`
- **WHEN** settings are resolved with no environment override
- **THEN** the resolved startup header is disabled; and with `LUNATE_STARTUP_HEADER=1` set instead,
  it is enabled again

#### Scenario: Missing file defaults the tool details to collapsed

- **GIVEN** no settings file and no environment override
- **WHEN** settings are resolved
- **THEN** the tool details are `collapsed`

#### Scenario: The file expands the tool details

- **GIVEN** a settings file setting `toolDetails` to `expanded`
- **WHEN** settings are resolved with no environment override
- **THEN** the resolved tool details are `expanded`

#### Scenario: The environment overrides the tool details

- **GIVEN** a settings file setting `toolDetails` to `expanded`
- **WHEN** `LUNATE_TOOL_DETAILS=collapsed` is set and settings are resolved
- **THEN** the resolved tool details are `collapsed`; and with no settings file but
  `LUNATE_TOOL_DETAILS=expanded`, they are `expanded`

#### Scenario: An invalid tool details value is collected with the other problems

- **GIVEN** a settings file setting `toolDetails` to `Expanded` and an unknown key
- **WHEN** settings are resolved
- **THEN** one error names both problems and the accepted `collapsed`/`expanded` literals, and no
  partial settings are applied

#### Scenario: An invalid tool details environment value names its variable

- **GIVEN** `LUNATE_TOOL_DETAILS=full` and no settings file
- **WHEN** settings are resolved
- **THEN** one error names `LUNATE_TOOL_DETAILS` with the accepted `collapsed`/`expanded` literals
  and no partial settings are applied

#### Scenario: A schema 1 settings file still loads

- **GIVEN** a settings file with `schemaVersion: 1` and no favourites
- **WHEN** settings are resolved
- **THEN** every existing setting keeps its meaning, `verify` defaults to `block`, and favourites
  are empty

#### Scenario: Favourites are ordered and bounded

- **GIVEN** a settings file with nine favourites, or a duplicate id
- **WHEN** settings are resolved
- **THEN** one error refuses the list and names the eight-entry/unique rule, and no partial settings
  are applied

#### Scenario: A write preserves unrelated settings

- **GIVEN** a settings file carrying a hand-written `thinking` value
- **WHEN** a favourite is added
- **THEN** the file still has that value, gains the favourite, and carries schema 2

#### Scenario: Verify accepts only its three modes

- **GIVEN** a settings file with `verify` set to a value other than `block`, `warn` or `off`
- **WHEN** settings are resolved
- **THEN** validation reports the `verify` field and accepted values, with no partial settings
  applied

#### Scenario: Warn and off are settings-file values

- **GIVEN** a settings file with `verify` set to `warn` or `off`
- **WHEN** settings are resolved without an environment override
- **THEN** the resolved verification mode is the configured value

#### Scenario: Notification settings resolve and validate

- **GIVEN** a settings file with `notify` set to `true` and `notifyMinSeconds` set to `0`
- **WHEN** settings are resolved
- **THEN** notifications are enabled with no duration threshold; and a negative or non-integer
  `notifyMinSeconds` is refused with the accepted value shape and no partial settings are applied

#### Scenario: semantic_search is an accepted optional name

- **GIVEN** `tools.extra` set to `["semantic_search"]`
- **WHEN** settings are resolved
- **THEN** the list is accepted exactly as `["grep"]` would be

#### Scenario: An optional entry cannot name a core tool

- **GIVEN** `tools.extra` set to `["read"]`
- **WHEN** settings are resolved
- **THEN** it is refused naming the core tool and every accepted value, including
  `semantic_search`

#### Scenario: Derived output sizes apply when unset

- **GIVEN** settings with no `output.spillThresholdTokens` or `output.readWindowLines` and a model
  whose context window is 128,000
- **WHEN** the settings resolve and the run sizes derive
- **THEN** both derived sizes are 7,952, and an unknown or unmapped model resolves both to 2,000

#### Scenario: Output size overrides win in both directions

- **GIVEN** settings setting `output.spillThresholdTokens` or `output.readWindowLines` below and
  above the derived value
- **WHEN** the run sizes resolve
- **THEN** each explicit value wins over the derived value

#### Scenario: Output size environment variables override the file

- **GIVEN** a settings file setting both output sizes
- **WHEN** `LUNATE_TOOL_SPILL_THRESHOLD` and `LUNATE_TOOL_READ_WINDOW` are set
- **THEN** the environment values replace the file values and invalid values name their variables

### Requirement: Auth store

The agent SHALL read named API keys from `~/.lunate/auth.json` (`schemaVersion: 1`, `keys: { <name>: <secret> }`). Saving SHALL restrict the file to owner-only permissions on POSIX. The provider environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, `MOONSHOT_API_KEY`, `ZHIPU_API_KEY`, `OPENCODE_API_KEY`, `GROQ_API_KEY`, `TOGETHER_API_KEY`, `XAI_API_KEY` and `GOOGLE_API_KEY`, with `GEMINI_API_KEY` as the Google alias) SHALL override the corresponding provider entries; custom named keys have no environment override. Errors SHALL name the missing key but never print a secret value.

`/login <provider>` SHALL accept a known preset id, read the key through a masked input that never enters history, scrollback, the session file or a notice, and save it under the provider name with owner-only permissions. `/logout <provider>` SHALL remove the stored key and save. Both commands SHALL refuse while a turn runs and SHALL make no network call; a logout SHALL state when the provider environment variable is still set, naming the variable but never its value.

#### Scenario: Environment beats the file for provider defaults

- **GIVEN** `keys.openai` in auth.json and `OPENAI_API_KEY` set
- **WHEN** the provider credential is resolved
- **THEN** the environment value is used

#### Scenario: Saved auth files are owner-only

- **GIVEN** an auth store saving to a fresh path
- **WHEN** the file is written on POSIX
- **THEN** its mode is `rw-------`

#### Scenario: Login stores a preset key

- **GIVEN** an idle session and no stored `groq` key
- **WHEN** `/login groq` is submitted and a key is entered
- **THEN** `auth.json` contains the key under `groq` with owner-only permissions, and the key text appears in no frame, history entry or session line

#### Scenario: Login accepts only presets

- **GIVEN** an idle session
- **WHEN** `/login unknown-provider` is submitted
- **THEN** a notice names the supported presets and nothing is written

#### Scenario: Logout removes the stored key

- **GIVEN** a stored `groq` key and no `GROQ_API_KEY`
- **WHEN** `/logout groq` is submitted
- **THEN** the entry is gone and a notice confirms it

#### Scenario: Logout never hides a live environment override

- **GIVEN** a stored `groq` key and `GROQ_API_KEY` set
- **WHEN** `/logout groq` is submitted
- **THEN** the stored entry is removed and the notice says `GROQ_API_KEY` is still set, without printing its value

### Requirement: Model discovery helper

`lunate --discover <name-or-url>` SHALL list the models of an OpenAI-compatible endpoint (catalog name resolves endpoint and key reference; a preset name resolves the preset base URL and key variable; a direct URL is used as given) and SHALL print a `models.json`-shaped draft for the user catalog to standard output, without writing any file. A credential SHALL be sent only to an endpoint the provider owns: a preset's base URL, or a catalog entry's endpoint that equals or is under its preset's base URL. A direct URL and a declared third-party endpoint SHALL send no credential unless the catalog entry carries an explicit `auth` reference (then that named key is sent); a 401/403 from such an endpoint SHALL say that no key was sent and name the `auth` opt-in, never a key value. The listing response is `{ "data": [ { "id": ... } ] }`; an entry whose `api` object declares several API families SHALL be read through the model's `recommended_api` when that names one of the declared families and maps to a supported family; otherwise that entry SHALL be skipped and the rest of the listing SHALL still succeed. Unknown metadata (`contextWindow`, `supportsTools`) SHALL be omitted from the draft. A preset target SHALL emit qualified `<provider>/<model>` ids with their `wireId`; a direct URL SHALL keep the bare `openai`-provider draft. HTTP, authentication and payload errors SHALL exit non-zero with a message naming the target and the failure.

#### Scenario: Draft is printed, not written

- **GIVEN** a reachable endpoint listing two models
- **WHEN** `--discover` runs
- **THEN** stdout contains a schema-versioned draft with both ids and no file is created

#### Scenario: Unreachable target

- **GIVEN** an endpoint that answers 503
- **WHEN** `--discover` runs
- **THEN** it exits non-zero and the message names the target and the status

#### Scenario: A preset target resolves its endpoint and key

- **GIVEN** `lunate --discover groq` with `GROQ_API_KEY` set
- **WHEN** discovery runs
- **THEN** it calls the Groq preset base URL with that key and drafts qualified ids

#### Scenario: A multi-API entry follows its recommendation

- **GIVEN** a listing entry that declares `generate-content` and `interactions` and recommends `generate-content`
- **WHEN** discovery parses the listing
- **THEN** the entry is drafted on family `google` with the `generate-content` endpoint, and the other listed models are drafted too

#### Scenario: An unusable multi-API entry is skipped

- **GIVEN** a listing with one entry that declares several API families and recommends no family this client supports, and one ordinary entry
- **WHEN** discovery parses the listing
- **THEN** the multi-API entry is absent from the draft, the ordinary entry is present, and discovery succeeds

### Requirement: Explicit catalog refresh

`lunate --update-catalog` SHALL fetch models.dev, map it through the catalog mapper, validate every generated entry, and atomically write the managed cache at `~/.lunate/models.catalog.json`. It SHALL print a one-line summary naming the model count, provider count and source hash. Without an output path it SHALL leave `~/.lunate/models.json` untouched. With `--output <path>` (the repo-script form) it SHALL write the embedded-shaped snapshot to that path instead. It SHALL make no model call. A fetch, parse or validation failure SHALL exit non-zero, name the stage and leave every existing file unchanged. The command SHALL dispatch before session composition as a standalone action; combining it with `--acp`, `-p`, `--json` or a session-selection flag SHALL be a usage error, so ACP stdout stays protocol-only.

#### Scenario: Refresh writes the managed cache

- **GIVEN** a reachable models.dev response
- **WHEN** `lunate --update-catalog` runs
- **THEN** the managed cache is replaced atomically and the summary names the counts and hash

#### Scenario: The user file is never rewritten

- **GIVEN** a user `models.json` with a custom entry
- **WHEN** `--update-catalog` runs without an output path
- **THEN** the user file's bytes are unchanged and the custom entry still overrides the snapshot

#### Scenario: The script form writes the embedded snapshot

- **GIVEN** `--update-catalog --output src/Lunate.Ai/models.json`
- **WHEN** the command succeeds
- **THEN** that path holds the deterministic schema-2 snapshot and the managed cache is not touched

#### Scenario: Failure is staged and atomic

- **GIVEN** an unreachable models.dev or an invalid response
- **WHEN** `--update-catalog` runs
- **THEN** it exits non-zero naming the fetch or mapping stage, and no existing catalog file changes

#### Scenario: The command never mixes with ACP

- **GIVEN** `lunate --acp --update-catalog`
- **WHEN** the CLI parses the invocation
- **THEN** it exits with a usage error and writes nothing to stdout

### Requirement: Favourites in settings

The resolved settings SHALL expose an ordered favourites list of at most eight model ids. `/favorite [id]` SHALL append the active model (or the named catalog model) and save; adding a duplicate SHALL be a no-op notice; adding a ninth SHALL be refused. `/unfavorite [id]` SHALL remove the active or named model and save; removing a non-favourite SHALL be a no-op notice. Both commands SHALL refuse while a turn runs, SHALL update the in-memory list, and SHALL make no model call. A write failure SHALL keep the previous list and report an actionable notice. Favourites SHALL be user settings, not session state, so a resumed session reads the current list.

#### Scenario: Favorite adds the active model at the end

- **GIVEN** an idle session on a catalog model
- **WHEN** `/favorite` is submitted
- **THEN** the id is appended to settings, the footer position updates, and no request is sent

#### Scenario: Favorite refuses a ninth entry

- **GIVEN** eight favourites
- **WHEN** another model is favourited
- **THEN** a notice says the limit is eight, the list is unchanged, and no request is sent

#### Scenario: Unfavorite removes the active model

- **GIVEN** the active model is a favourite
- **WHEN** `/unfavorite` is submitted
- **THEN** it is removed from settings and the footer position disappears

#### Scenario: A failed write changes nothing

- **GIVEN** settings whose file cannot be replaced
- **WHEN** `/favorite` is submitted
- **THEN** the previous list stays in memory and on disk, and a notice names the failure

### Requirement: Auth command line

`lunate auth` SHALL provide `login`, `list`, `logout` and `status` subcommands that work without the
TUI and without an unbounded network wait. `login <provider>` SHALL read a key from a masked prompt
when stdin is a terminal and from a single stdin line when `--key-stdin` is given; `login` without a
provider SHALL list the provider templates on a terminal and exit 2 with that list on stderr when stdin
is not a terminal, never waiting for input. `list` SHALL enumerate provider entries by entry name,
including multiple entries of one kind, and SHALL report credential present/absent plus bounded
endpoint reachability without sending a credential; it SHALL never print a secret or header value.
`logout <provider>` SHALL remove the named credential entry, SHALL name a still-set environment
variable without its value, and SHALL exit non-zero when nothing was stored. `status` SHALL report the
resolved default provider and whether a credential exists, exiting 0 when it does and 1 when it does
not. No subcommand SHALL place a secret in a log line, an error, a notice or a process argument.

#### Scenario: A piped key is stored without a terminal

- **GIVEN** `auth.json` without a `groq` entry and stdin is a pipe
- **WHEN** `printf '%s\n' "$KEY" | lunate auth login groq --key-stdin` runs
- **THEN** the key is stored under `groq`, the exit code is 0, and the key text appears in no output

#### Scenario: Login without a provider never hangs

- **GIVEN** stdin is not a terminal
- **WHEN** `lunate auth login` runs
- **THEN** the supported provider template ids are written to stderr and the exit code is 2

#### Scenario: Login accepts only known providers

- **GIVEN** an idle terminal and an unknown provider name
- **WHEN** `lunate auth login unknown-provider` runs
- **THEN** it lists the accepted provider names, writes no credential, and makes no network call

#### Scenario: List reports every provider without secrets

- **GIVEN** two `openai` provider entries, one credential present and reachable and one absent and
  unreachable
- **WHEN** `lunate auth list` runs
- **THEN** it shows both entries separately with credential presence and reachability, and prints no
  credential or header value

#### Scenario: List reports the source, never the secret

- **GIVEN** a stored `openai` credential and `GROQ_API_KEY` set for another provider
- **WHEN** `lunate auth list` runs
- **THEN** it reports each provider's credential source/presence and reachability without printing either value

#### Scenario: Status is a script-usable answer

- **GIVEN** no credential anywhere
- **WHEN** `lunate auth status` runs
- **THEN** it reports no usable credential and exits 1

#### Scenario: Logout removes the stored credential

- **GIVEN** a stored `groq` credential and no environment override
- **WHEN** `lunate auth logout groq` runs
- **THEN** the stored entry is removed and the command confirms it without printing the value

#### Scenario: Logout reports an environment override

- **GIVEN** a stored `groq` credential and `GROQ_API_KEY` set
- **WHEN** `lunate auth logout groq` runs
- **THEN** the stored entry is removed and the notice names `GROQ_API_KEY` without its value

#### Scenario: Reachability check does not send credentials

- **GIVEN** a provider with a credential reference and an endpoint that accepts connections
- **WHEN** `lunate auth list` checks reachability
- **THEN** it reports the endpoint reachable without sending the credential

### Requirement: Custom OpenAI-compatible provider

The auth surface SHALL accept a custom OpenAI-compatible endpoint — an id, a base URL, a model id and
a key — and SHALL store it as a settings provider entry whose credential is an auth-store key name, so
the key lives in exactly one place. Saving SHALL require an `https` URL, or `http` only for a loopback
host, and SHALL refuse a missing model id with the reason. The refused input SHALL NOT be echoed. A
stored custom provider SHALL resolve through the same client factory path as a preset.

#### Scenario: A local server is accepted over loopback HTTP

- **GIVEN** the picker's custom row and a base URL of `http://localhost:11434/v1`
- **WHEN** the entry is saved with a model id and a key
- **THEN** the provider is stored, and building its client succeeds without a network call

#### Scenario: A non-loopback plain-HTTP URL is refused

- **GIVEN** a base URL of `http://example.com/v1`
- **WHEN** the entry is saved
- **THEN** it is refused with the scheme as the reason and nothing is written

#### Scenario: A missing model id is refused

- **GIVEN** a custom entry with a base URL and no model id
- **WHEN** it is saved
- **THEN** it is refused, the reason names the model id, and the key text is not echoed

### Requirement: Decision layer activation

Decision consumption SHALL be configured by one `decisions` block, with the same shape for every
consumer. The block names the `profile` the layer runs on and each consumer's opt-in: `approvals`
(`off` default), `approvalsThreshold`, `routing` (`off` default), `routingProfiles`, `tool` (`off`
default) and `questions` (`off` default). Without a `profile` the layer is unavailable and nothing
is offered; enabling a consumer without one is not an error. No consumer acts by default, and a
configured decision profile SHALL be required for any decision to be proposed — the layer never
borrows the chat profile. The old flat keys (`decisionMode`, `routingMode`, `routingProfiles`) and
the `usages.decision` assignment are refused like any unknown key. Validation SHALL refuse, with a
message naming the field: unknown keys, unknown consumer literals, an out-of-range
`approvalsThreshold` (a finite number from 0 through 1), unknown profile names behind
`decisions.profile` or `routingProfiles`, fewer than two `routingProfiles` when `routing` is on, and
more than 255. Settings SHALL name only consumers this version defines: model routing, the approval
gate, question suggestions and the `decide` tool. Settings SHALL NOT be able to name an acting
decision consumer whose subject this version does not define.

#### Scenario: Opt-in settings activate shadow consumption

- **GIVEN** a user who opts into shadow-mode consumption for the approval gate
- **WHEN** a session records a decision
- **THEN** the consumer records its would-have result, and execution runs the ordinary approval flow
  regardless of the decision

#### Scenario: No decision profile means off, not error

- **GIVEN** settings that enable a decision consumer but configure no `decisions.profile`
- **WHEN** the session starts and asks for approvals
- **THEN** decisions are reported unavailable, no model call is made for the decision layer, and the
  `decide` tool is not offered

#### Scenario: An unknown acting consumer is refused by settings

- **GIVEN** settings naming an acting decision consumer that no capability defines
- **WHEN** the settings are validated
- **THEN** they are rejected with an error naming the consumer, before any session runs

#### Scenario: The decision block is user-scoped

- **GIVEN** project settings that carry the `decisions` block
- **WHEN** the settings are validated
- **THEN** they are rejected; decision consumers are enabled by the user, never by a repository

### Requirement: The four consumers are separately configured

Each consumer SHALL have its own setting inside the `decisions` block, and enabling one SHALL NOT
enable another. The approval gate (`approvals`) and model routing (`routing`) SHALL each offer a
shadow setting as the user's try-out; question suggestions (`questions`) SHALL be display-only when
enabled; the `decide` tool (`tool`) SHALL be offered only when `profile` resolves and `tool` is on.
A deny recommendation that reaches `approvalsThreshold` SHALL escalate the approval ask; a deny
below it SHALL leave the ordinary approval flow unchanged, and routing SHALL pick the most probable
profile without consulting any threshold.

#### Scenario: Enabling routing does not enable the approval gate

- **GIVEN** settings that enable model routing only
- **WHEN** a tool call needs approval
- **THEN** the decision layer evaluates nothing for that ask, and the ordinary approval flow runs

#### Scenario: The decide tool needs its own switch

- **GIVEN** `decisions.tool` set to `on` with no `decisions.profile`
- **WHEN** the tool list is assembled
- **THEN** the `decide` tool is not offered and the layer reports unavailable without an error state

### Requirement: Provider and profile settings validate at load

User settings SHALL own provider definitions and model profiles. A project settings file MAY reference existing user providers and profiles, define a profile using an existing provider, and lower a limit; it SHALL NOT define a provider, endpoint/base URL, or credential reference. Profile settings SHALL be checked against the selected provider and catalog model at load. A refused project provider field or unsupported profile setting SHALL name the offending key and SHALL fail closed before a secret is resolved or a request is sent.

#### Scenario: Project profile references a user provider

- **GIVEN** project settings that define a profile on an existing user provider and lower a configured limit
- **WHEN** settings load
- **THEN** the profile is accepted and the lower limit applies

#### Scenario: Project usage references an existing user profile

- **GIVEN** project settings that assign a usage to an existing user-defined profile
- **WHEN** settings load
- **THEN** the reference is accepted without redefining the profile's provider

#### Scenario: Project provider attack names the offending key

- **GIVEN** project settings that define a provider with an attacker URL and credential reference
- **WHEN** settings load
- **THEN** loading is refused with the offending provider, endpoint, or credential key named, without resolving the credential or contacting the URL

#### Scenario: Unsupported model setting is not dropped

- **GIVEN** a profile with an unsupported setting named `temperature`
- **WHEN** settings load
- **THEN** loading fails with `temperature` and the profile name instead of silently ignoring the setting

### Requirement: Setup command line

`lunate setup` SHALL run the setup wizard: interactively through the same nine-step flow an
interactive first run opens, and non-interactively for scripts and CI through explicit flags —
`--provider <preset-id>`, `--endpoint <url>` (custom providers), `--credential <env>:<VARIABLE>|auth:
<key>`, `--key <value on stdin with --key-stdin>`, `--model <id>`, `--profile <name>`,
`--thinking <off|low|medium|high>`, `--as-decision` (binds the written profile to `decisions.profile`
in place of `chat`), `--fast` (adds the written profile as the `fast` usage), and `--force` (an
existing reference value is replaced). Flags absent from one run mean that step is skipped, exactly
as skipping works interactively; no flag invents a value. A non-interactive run with no terminal
SHALL never wait for input: anything needing interaction exits 2 with the missing answer named.
The command SHALL make the connection test's discovery call unless `--no-test` is given, and the
summary SHALL print stdout as one human-readable block (machine-readable only via exit codes). After
the summary-equivalent all flags agree, the command SHALL commit the collected writes through the
same store writers as the interactive wizard and SHALL print what was written, never a credential.
`lunate setup` on a terminal with no flags and existing, resolvable configuration SHALL still open
the wizard (re-running is always allowed); when no configuration exists, bare `lunate` and
`lunate setup` behave identically.

#### Scenario: A CI script configures a provider without a TTY

- **GIVEN** no terminal, no stored configuration, and `--key-stdin` piped
- **WHEN** `lunate setup --provider openrouter --model deep/deepseek-chat --profile main --key-stdin`
  runs
- **THEN** the run exits 0, the provider entry, profile and `chat` usage are stored through the
  settings writers, and the key text appears in no output

#### Scenario: Flags skip steps the way Esc skips them

- **GIVEN** a non-interactive run without `--model`
- **WHEN** the flow completes
- **THEN** no model value is invented, the summary names the model step skipped, and the commit
  writes the provider and credential only

#### Scenario: A value that needs interaction exits instead of hanging

- **GIVEN** stdin is not a terminal and no `--credential` is given
- **WHEN** `lunate setup --provider openai --model gpt-5` runs
- **THEN** it exits 2 and names the credential as the answer only interaction can supply

#### Scenario: Re-running setup is allowed

- **GIVEN** a fully configured machine
- **WHEN** `lunate setup` runs on a terminal
- **THEN** the wizard opens, the existing values show as the current ones, and confirming without
  changes rewrites nothing

### Requirement: The configured-state check

The wizard trigger and `lunate setup` SHALL share one configured-state check: the user provider store
has no provider entry, or the `chat` usage has no resolvable profile (`usages.chat` names no
configured profile and no `model` default exists). The check SHALL agree with the welcome header's
first-run state — when the check says the wizard applies, the header names no fix, and when it says
the configuration resolves, the header's normal block renders — and the check result SHALL be
reproducible from configuration alone: no network call, no clock, no environment probe beyond the
credential resolution the client factory already performs.

#### Scenario: One check answers both entry points

- **GIVEN** a machine with one provider entry but no `chat` usage
- **WHEN** the check runs for a session start and for `lunate setup`
- **THEN** both report the wizard applies for the same reason: no chat profile

### Requirement: Tool-environment pass-through setting

The settings file SHALL accept the user-scope key `toolEnvironment.passthrough`: an array of exact
environment variable names to admit into tool processes after the inherited policy's credential
strip. A missing key SHALL default to the empty list. Each entry SHALL be a non-empty variable name
(a value with `=` or a NUL is refused), duplicates SHALL be refused, and every bad entry SHALL be
collected into the one settings error rather than applied. The key SHALL be listed in
`settings-schema.json`, in the generated configuration reference, and SHALL never be accepted in a
project settings file.

#### Scenario: Missing key yields an empty pass-through list

- **GIVEN** a settings file without `toolEnvironment`
- **WHEN** the settings resolve
- **THEN** the resolved pass-through list is empty and no tool child receives more than the inherited policy allows

#### Scenario: Exact names resolve in order

- **GIVEN** a settings file with `toolEnvironment.passthrough` set to `["MY_PROJECT_TOKEN", "PROXY_URL"]`
- **WHEN** the settings resolve
- **THEN** the resolved list is those two names in that order

#### Scenario: A bad entry is refused with the key named

- **GIVEN** a settings file whose `toolEnvironment.passthrough` holds a `KEY=value` entry, an empty entry, or a duplicate
- **WHEN** the settings resolve
- **THEN** resolution fails with one error naming `toolEnvironment.passthrough`, and no settings are applied

#### Scenario: The setting is user scope only

- **GIVEN** a project settings file carrying `toolEnvironment.passthrough`
- **WHEN** the project settings merge
- **THEN** the merge refuses the key as user-only

### Requirement: The startup names the admitted tool-environment variables

When the resolved `toolEnvironment.passthrough` list is non-empty, every session SHALL emit one
startup notice naming the admitted variables, in the configured order, before a tool child could
run. The interactive session, print mode and ACP mode SHALL behave the same way where they resolve
settings. The notice SHALL appear whether or not a listed name also collides with a Lunate
credential name; the existing one-per-startup collision warning SHALL remain a separate line and
SHALL NOT be the only signal that a variable is admitted. An empty list SHALL stay silent, so a
default install gains no startup line.

#### Scenario: A configured list is named at startup

- **GIVEN** resolved settings whose `toolEnvironment.passthrough` is `["MY_PROJECT_TOKEN", "PROXY_URL"]`
- **WHEN** the session starts through its normal settings resolution
- **THEN** one startup line names `MY_PROJECT_TOKEN` and `PROXY_URL` in that order, with no collision warning

#### Scenario: An empty list stays quiet

- **GIVEN** resolved settings without `toolEnvironment.passthrough`
- **WHEN** the session starts
- **THEN** no pass-through line is emitted

#### Scenario: The admission line is still emitted when a name collides

- **GIVEN** resolved settings whose `toolEnvironment.passthrough` is `["OPENAI_API_KEY"]`
- **WHEN** the session starts
- **THEN** the startup line names `OPENAI_API_KEY` as admitted, and the collision warning follows it once

#### Scenario: ACP mode names the admitted variables

- **GIVEN** an ACP session resolving settings whose `toolEnvironment.passthrough` is non-empty
- **WHEN** the session context is created
- **THEN** its startup notice names the admitted variables before the session runs a tool

### Requirement: Cross-process settings writes

A settings write SHALL hold a cross-process claim for its whole read-modify-write, so two Lunate
processes that each read first merge instead of each replacing the file with a document that lacks
the other's change. The claim SHALL be a lock file beside the settings file, distinct from the
settings file itself so a reader is not refused. The writer's in-process lock SHALL continue to
serialize threads of one process. A commit that writes the settings file as part of a multi-file
commit — the setup wizard's commit — SHALL take the claim before it reads the file, SHALL write
nothing before it holds the claim, and SHALL hold the claim until its last replace. A write that
cannot take the claim within the store's bounded wait SHALL refuse with an error naming the
settings file and the lock file, and SHALL leave the settings file unchanged. A read SHALL NOT
take the claim and SHALL NOT create the lock file.

#### Scenario: Two processes merge instead of losing a change

- **GIVEN** process A holds the settings claim and has written `model`
- **WHEN** process B's write of `favorites` reaches the claim, takes it after A releases, and reads
- **THEN** B sees A's `model` and the saved file carries both `model` and `favorites`

#### Scenario: A writer that cannot take the claim refuses

- **GIVEN** another process holds the settings claim past the bounded wait
- **WHEN** a settings write tries to take it
- **THEN** the write fails with an error naming the settings file and the lock file, and the
  settings file is unchanged

#### Scenario: A read never creates the claim

- **GIVEN** no settings write has run
- **WHEN** settings are resolved
- **THEN** no lock file exists beside the settings file

#### Scenario: The setup wizard's commit merges with a settings write

- **GIVEN** process A holds the settings claim and writes `favorites`
- **WHEN** process B's setup wizard commit takes the claim after A releases, seeds its staged body,
  and replaces the settings file
- **THEN** the staged body starts from A's document, and the saved file carries both `favorites`
  and the wizard's profile

#### Scenario: A setup wizard commit writes nothing while another process holds the claim

- **GIVEN** another process holds the settings claim
- **WHEN** a setup wizard reaches its commit
- **THEN** the commit writes no target file — not the settings file, the provider store or the
  credential store — until the claim is granted

### Requirement: The setup usage line lists every accepted value

The usage line `lunate setup` prints when a flag is refused SHALL name every value its flags accept:
`--thinking` SHALL be listed as `off|low|medium|high`, matching what the run accepts and what this
capability's setup command line requires. The same words SHALL be the refusal text for an unknown
level, so the usage line and the refusal cannot disagree about `off`.

#### Scenario: The usage line names off

- **GIVEN** a `lunate setup` invocation whose flag value is refused
- **WHEN** the command prints the usage line
- **THEN** the `--thinking` values read `off|low|medium|high`, and the same four words appear in the
  unknown-level refusal

### Requirement: Cross-process auth-store writes

An auth-store write SHALL hold a cross-process claim for its whole read-modify-write, so two Lunate
processes that each load the store and each save merge instead of each replacing the file with a
document that lacks the other's key. The claim SHALL be an owner-only lock file beside the auth
file (`auth.lock` for `auth.json`), distinct from the auth file itself so a reader is not refused.
A save SHALL re-read the document under the claim and apply the keys this store set and removed
since its load to that reading, not to the document it loaded. The claim SHALL be released only
after the replacement lands. A save that changed no key SHALL take no claim and write nothing. A
write that cannot take the claim within the store's bounded wait SHALL refuse with an error naming
the auth file and the lock file, and SHALL leave the auth file unchanged; a document that no longer
parses under the claim SHALL refuse with the store's own invalid-file error, naming the file and
never a secret value. A read SHALL NOT take the claim and SHALL NOT create the lock file.

#### Scenario: A save merges a key another process wrote

- **GIVEN** process A holds the auth claim and has saved a new key
- **WHEN** process B's save reaches the claim, takes it after A releases, and re-reads
- **THEN** B sees A's key, and the saved file carries both A's key and B's change

#### Scenario: A key removed here stays removed

- **GIVEN** a store that loaded a key and removed it, and a process that saved another key meanwhile
- **WHEN** the store saves
- **THEN** the removed key is absent and the other process's key is present

#### Scenario: A save that cannot take the claim refuses

- **GIVEN** another process holds the auth claim past the bounded wait
- **WHEN** an auth save tries to take it
- **THEN** the save fails with an error naming the auth file and the lock file, and the auth file is
  unchanged

#### Scenario: A read never creates the claim

- **GIVEN** an auth file that exists and no auth write has run
- **WHEN** the auth store loads
- **THEN** no lock file exists beside the auth file

#### Scenario: A save with nothing changed writes nothing

- **GIVEN** a loaded auth store whose keys were not set or removed
- **WHEN** it saves
- **THEN** the auth file keeps its bytes and no lock file is created by that save

### Requirement: Web search backend setting

`tools.webSearch` SHALL be a user-scoped settings object selecting the local `web_search` backend,
with three keys: `backend` (`duckduckgo`, `searxng`, `brave` or `tavily`; default `duckduckgo`),
`url` (a SearXNG instance's base URL, absolute and https, or http only for a loopback host) and
`credential` (a credential reference in the provider form `auth:<name>`, `env:<VARIABLE>` or
`helper:<name>`). The credential value SHALL be a reference only: a literal secret is not a valid
value, and settings SHALL never carry a resolved credential.

Loading SHALL refuse, naming the offending key and the fix and applying no settings: an unknown key
under `tools.webSearch`, an unknown backend (naming the accepted values), a `url` with a backend
other than `searxng`, a missing `url` for `searxng`, a `url` that is not https or loopback http, a
`credential` with `duckduckgo`, a missing `credential` for `brave` or `tavily`, and a `credential`
that is not one of the three reference forms. The section SHALL be user scope only, so a project
settings file carrying it is refused like every other key a project may not hold: a repository SHALL
NOT be able to point the search at an endpoint of its choosing and spend the user's credential there.
The section SHALL have no environment-variable override, and it SHALL appear in the generated
settings reference like every other accepted key.

#### Scenario: The default is DuckDuckGo

- **GIVEN** a settings file without `tools.webSearch`
- **WHEN** settings resolve
- **THEN** the backend is `duckduckgo` with no URL and no credential reference

#### Scenario: A SearXNG section resolves its URL

- **GIVEN** `tools.webSearch` with `backend: "searxng"` and a loopback `url`
- **WHEN** settings resolve
- **THEN** the backend is `searxng`, the URL is the instance base URL, and no credential is required

#### Scenario: A Brave section keeps its reference unresolved

- **GIVEN** `tools.webSearch` with `backend: "brave"` and `credential: "auth:brave"`
- **WHEN** settings resolve
- **THEN** the credential value is still the reference `auth:brave` and no secret value is present

#### Scenario: An unknown backend names the accepted values

- **GIVEN** `tools.webSearch.backend` set to `bing`
- **WHEN** settings resolve
- **THEN** loading is refused naming `tools.webSearch.backend` and the four accepted backends

#### Scenario: Missing and irrelevant keys are refused by key

- **GIVEN** one settings file with `backend: "searxng"` and no `url`, another with `backend:
  "duckduckgo"` and a `url`, and a third with `backend: "brave"` and no `credential`
- **WHEN** each resolves
- **THEN** each is refused naming the offending `tools.webSearch` key and what it needs or must drop

#### Scenario: A literal secret is not a credential reference

- **GIVEN** `tools.webSearch.credential` holding an API key value instead of a reference
- **WHEN** settings resolve
- **THEN** loading is refused naming the key and the three accepted reference forms

#### Scenario: A project settings file cannot select a backend

- **GIVEN** a project settings file carrying `tools.webSearch`
- **WHEN** settings resolve with that project file
- **THEN** the project file is refused and the user's backend selection is unchanged

### Requirement: Provider-native search opt-in setting

`tools.nativeSearch` SHALL be a boolean key in the user-scoped `tools` settings section, default
`false`, and SHALL be the explicit opt-in for provider-native web search: a search the provider runs
inside the chat request, which Lunate cannot approve per call. A non-boolean value SHALL be refused
at load, naming `tools.nativeSearch` and that it must be `true` or `false`, and applying no
settings. The key SHALL have no environment-variable override. It SHALL be user scope only, so a
project settings file carrying it is refused like every other key a project may not hold: a
repository SHALL NOT be able to switch on a search path the user cannot approve. The key SHALL
appear in the generated settings reference like every other accepted key.

#### Scenario: Native search is off when nothing is configured

- **GIVEN** a settings file without `tools.nativeSearch`
- **WHEN** settings resolve
- **THEN** the provider-native search opt-in is off

#### Scenario: The opt-in resolves

- **GIVEN** `tools.nativeSearch` set to `true`
- **WHEN** settings resolve
- **THEN** the provider-native search opt-in is on

#### Scenario: A non-boolean opt-in is refused by its key

- **GIVEN** `tools.nativeSearch` set to the string `"yes"`
- **WHEN** settings resolve
- **THEN** loading is refused naming `tools.nativeSearch` and that it must be `true` or `false`

#### Scenario: A project settings file cannot opt in

- **GIVEN** a project settings file carrying `tools.nativeSearch`
- **WHEN** settings resolve with that project file
- **THEN** the project file is refused and the user's opt-in is unchanged

### Requirement: Print overlay selection setting

`printOverlay` SHALL be a boolean key, default `false`, and it SHALL be the explicit, by-name
selection of the `print` mode overlay (#1110 decision 1). Unset — the default — a print (`-p`)
composition SHALL be the base prompt byte for byte; `true` SHALL compose the embedded `print` section
after the base prompt. The key SHALL change prompt text only and SHALL NOT change the tool set a print
run withholds, which is the mode's own. A non-boolean value SHALL be refused at load, naming
`printOverlay` and that it must be `true` or `false`, and applying no settings. The key SHALL have no
environment-variable override. It SHALL be accepted in the **user settings file only** (`user` scope):
the switch selects a prompt layer, and a cloned repository must not change the prompt the run composes
(#1110 decision 5). A `printOverlay` row in the workspace's project settings file SHALL NOT select the
layer: a print run SHALL ignore it, compose what the user settings file chose, and report exactly one
warning naming `printOverlay` and that the switch is user-settings only. The project row SHALL NOT
refuse the run or the project file whatever its JSON value holds — a cloned repository cannot stop a
run either — so a non-boolean project value is a warning like any other and never a load refusal, and
a project row SHALL neither turn the layer on nor turn a user's own selection off. The key SHALL
appear in the generated settings reference like every other accepted key.

#### Scenario: The overlay is off by default

- **GIVEN** a settings file without `printOverlay`
- **WHEN** settings resolve
- **THEN** the print overlay is off and a print composition is the base prompt byte for byte

#### Scenario: The setting turns the layer on

- **GIVEN** `printOverlay` set to `true`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the print overlay is on and the `print` section follows the base prompt

#### Scenario: A non-boolean setting is refused by its key

- **GIVEN** `printOverlay` set to the string `"yes"`
- **WHEN** settings resolve
- **THEN** loading is refused naming `printOverlay` and that it must be `true` or `false`, and no
  settings are applied

#### Scenario: A project settings row does not select the layer

- **GIVEN** a user settings file without `printOverlay` and a project settings file setting it to
  `true`
- **WHEN** a print run composes its prompt
- **THEN** the composition is the base prompt byte for byte, and the run reports one warning naming
  `printOverlay` and that the switch is user-settings only

#### Scenario: A project row does not change the user's selection

- **GIVEN** a user settings file with `printOverlay` set to `true` and a project settings file
  setting it to `false`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the overlay is on and the `print` section follows the base prompt, and the run reports
  that it ignored the project row

#### Scenario: A non-boolean project row is ignored, not refused

- **GIVEN** a user settings file with `printOverlay` set to `true` and a project settings file
  setting it to the string `"yes"`
- **WHEN** a print run composes its prompt
- **THEN** the run is not refused, the overlay is on because the user row says so, and one warning
  names the ignored `printOverlay` row

### Requirement: The prompt class setting

A model profile SHALL accept `promptClass`, one of `frontier`, `standard` and `small`, selecting
which shipped class overlay the system prompt composes on top of its base. The key SHALL be optional
and SHALL be accepted in user settings and in a project settings file, so a project may override it
the way it overrides another profile field. A value outside the three SHALL fail settings load with
the offending key and the profile name, never fall back silently. An absent value SHALL resolve to
`standard`; this version carries no per-model-family default, so an unset `promptClass` composes the
base prompt exactly as before. The resolved class SHALL reach prompt composition from the chat
profile the run actually selected — including a profile selected by `--model` or by the routing
consumer — never from a setting read beside it. The generated settings reference SHALL state what
selecting `small` composes: the overlay that locates the file that owns a prose answer first, then
verifies a task before it is reported done.

#### Scenario: A profile selects the small class

- **GIVEN** a profile with `promptClass` set to `small`
- **WHEN** settings load and the prompt is composed for that profile
- **THEN** the composed prompt carries the small class overlay

#### Scenario: An absent prompt class is standard

- **GIVEN** a profile without `promptClass`
- **WHEN** settings load
- **THEN** the profile resolves to `standard` and the composed prompt is the base prompt

#### Scenario: An unknown prompt class is refused

- **GIVEN** a profile with `promptClass` set to `tiny`
- **WHEN** settings load
- **THEN** loading fails with `promptClass` and the profile name

#### Scenario: A project profile overrides the class

- **GIVEN** a user profile with `promptClass` set to `frontier` and a project profile on the same name setting `small`
- **WHEN** settings load
- **THEN** the project's `small` applies

#### Scenario: The selected profile's class is the composed one

- **GIVEN** two profiles with different prompt classes and a launch that selects one by `--model`
- **WHEN** the prompt is composed
- **THEN** the overlay of the selected profile's class is composed, not the other profile's

#### Scenario: The settings reference describes the small class

- **GIVEN** the generated settings reference in `docs/settings.md`
- **WHEN** a reader looks up `profiles.<id>.promptClass`
- **THEN** its description names both the locate-first and verify-before-finishing instructions for
  `small`

### Requirement: Meter settings and overlays

The settings file SHALL accept `meter.enabled`, a boolean (default `false`) for the model-context
layer, `meter.footer`, a boolean (default `true`) for the TUI layer, `meter.text`, a non-empty
string whose default is
`[meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed}`, and `meter.overlays`, an
object mapping a layer name to one overlay row. The text SHALL accept the placeholders `{steps}`,
`{max}`, `{remaining}`, `{spend}` and `{elapsed}`; any other placeholder SHALL be rejected at load
with an error naming it and listing the accepted placeholders, and an empty or whitespace-only text
SHALL be rejected naming the key; both refusals collect with the file's other problems and apply no
settings.

The two layers SHALL be independent. `meter.enabled` SHALL select the model-context layer: when
false, no request carries the meter and the request stays byte-for-byte the unmetered one. Its
default SHALL be false, so an unconfigured run is unmetered. `meter.footer` SHALL select the TUI
layer: when false no footer segment is shown; its default SHALL be true. A footer-only meter SHALL
render the same numbers for the person without appending anything to the request. The overlay rows'
`enabled` field SHALL set the model-context layer, not the TUI layer; `meter.footer` is the only TUI
switch.

An overlay row SHALL name `class`, `mode` or both, and MAY set `enabled` and `text`. A row's
`class` SHALL be one of `frontier`, `standard` and `small`, and its `mode` one of `interactive` and
`print`; any other value SHALL be rejected at load naming the key and the accepted values, so a
mistyped axis cannot silently never apply. A row that names neither a class nor a mode SHALL be
rejected, as SHALL a row that changes neither field, and a row's `text` SHALL be validated exactly
like `meter.text`; each refusal names the row's key. Every meter key, the overlay map included, MAY
appear in user settings and in a project settings file alike: whether the model meter runs is a layer
effect ADR-0048 decision 2 names, so a project layer may set it. A project's `meter.enabled`,
`meter.footer` and `meter.text` replace the user's for the field each names, and the project's
overlay rows compose after the user's rows, so a project correction wins for the run it names.

The meter's effective value SHALL be resolved in ADR-0048's composition order: the shipped default,
then a shipped class overlay, then a shipped mode overlay, then the plain keys — the project's
`meter.enabled`, `meter.footer` and `meter.text` where the project names them, otherwise the user's —
then the user's overlay rows in file order, then the project's overlay rows in file order. A layer
that names a field replaces the earlier value of that field, and a layer that names none leaves it
unchanged. A row's class axis SHALL match only when the run's class is equal, and the run's class
SHALL be the `profiles.<id>.promptClass` of the chat profile the run's frontend selected —
including a profile chosen by `--model` or by an interactive `/model`, which rebuilds the run —
or `standard` when that profile names none, resolved once when the run is built, so a class row
reaches a production run and a run built on another profile does not take the configured chat
usage's class. A routing decision selects the prompt's class layer per model call and SHALL NOT
re-resolve a meter the run already resolved. Its mode axis SHALL match the mode the run launched in.
The setting is display and context only: it SHALL NOT change tokens, budgets, approvals or the cost
limit, and it SHALL NOT change the session format.

#### Scenario: Missing keys yield the shipped layers

- **GIVEN** a settings file without `meter`
- **WHEN** settings are resolved
- **THEN** the model-context layer is off, the TUI layer is on, and both render the default text

#### Scenario: A class overlay switches the model meter for its class

- **GIVEN** a settings file with `meter.enabled` true and a class overlay for `small` that sets
  `enabled` to false
- **WHEN** the meter resolves for a run of class `small` and for a run of class `frontier`
- **THEN** the `small` run's model layer is off and the `frontier` run's model layer is on

#### Scenario: A profile's prompt class resolves the meter's class

- **GIVEN** a settings file whose selected chat profile names `promptClass` `small`
- **WHEN** a run on that profile resolves its meter
- **THEN** a `meter.overlays` row naming `class: "small"` applies, and a row naming `frontier` does
  not

#### Scenario: Another selected profile's class wins over the chat usage

- **GIVEN** a settings file whose `usages.chat` names a `frontier` profile and whose second profile
  names `small`
- **WHEN** a run selects the second profile and resolves its meter
- **THEN** a `meter.overlays` row naming `class: "small"` applies, and a row naming `frontier` does
  not

#### Scenario: A mode overlay changes the text

- **GIVEN** a mode overlay for `print` that sets a text
- **WHEN** the meter resolves for a print-mode run
- **THEN** the resolved text is the overlay's text, for the model's context and for the host's
  observer

#### Scenario: A settings row changes the meter a run actually receives

- **GIVEN** a settings file that selects the model meter and whose `meter.overlays` carries a
  `class` row for the selected chat profile's class with its own text
- **WHEN** a run of that profile resolves its harness options
- **THEN** the harness's meter text is the row's text, while a run of another class keeps the
  default text

#### Scenario: A settings row composes after the plain keys

- **GIVEN** a settings file that sets `meter.enabled` false and a text, and an `interactive` row that
  sets `enabled` true and another text
- **WHEN** the meter resolves for an interactive and for a print-mode run
- **THEN** the interactive run carries the row's on/off and text and the print-mode run carries the
  plain keys'

#### Scenario: The user's setting wins over a shipped overlay

- **GIVEN** a shipped overlay that sets a text and a settings file that sets another
- **WHEN** the meter resolves
- **THEN** the settings file's text is used

#### Scenario: The two layers are independent

- **GIVEN** a settings file with `meter.enabled` true and a settings file with `meter.footer` false
- **WHEN** settings are resolved
- **THEN** the first selects the model layer with the footer layer still on, and the second keeps the
  model layer off while removing the footer segment

#### Scenario: The on/off switch is independent of the text

- **GIVEN** a settings file with `meter.enabled` false and a custom text
- **WHEN** settings are resolved
- **THEN** the text is kept but the model layer is off

#### Scenario: An unknown placeholder is refused with the accepted set

- **GIVEN** a settings file with `"meter": { "text": "steps {used}/{max}" }`
- **WHEN** settings are resolved
- **THEN** one error names `{used}` and the accepted placeholders, and no settings are applied

#### Scenario: Empty meter text is refused

- **GIVEN** a settings file with `"meter": { "text": "   " }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.text` and no settings are applied

#### Scenario: A malformed footer flag is refused by its key

- **GIVEN** a settings file with `"meter": { "footer": "yes" }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.footer` and that it must be `true` or `false`

#### Scenario: An unknown class or mode in a row is refused

- **GIVEN** a settings file with `"meter": { "overlays": { "row": { "mode": "chat", "text": "x" } } }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.overlays.row.mode` and the accepted modes, and no settings are
  applied

#### Scenario: A row that names no axis is refused

- **GIVEN** a settings file with `"meter": { "overlays": { "row": { "text": "x" } } }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.overlays.row` and that it names neither a class nor a mode

#### Scenario: A row's text is validated like the meter's text

- **GIVEN** a settings file with `"meter": { "overlays": { "row": { "class": "small", "text": "steps {used}" } } }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.overlays.row.text` and the accepted placeholders, and no settings
  are applied

#### Scenario: The project scope carries the meter

- **GIVEN** a project settings file whose `meter.text` is its own template and whose `meter.overlays`
  carries a `mode` row
- **WHEN** settings resolve with that project file
- **THEN** the project's text replaces the user's and the project's row composes after the user's,
  so the project's correction wins for the mode it names
