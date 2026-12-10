# print-mode Specification

## Purpose
Print mode is the non-interactive frontend: it runs one prompt to completion and exits with a clean contract — the final answer on stdout, the full event stream as JSON lines with `--json`, diagnostics on stderr, and semantic exit codes. Because nobody can be asked for approval, it maps the resolved approval policy onto tool risk deterministically (`--yolo` is the per-run escape hatch), so unattended runs are scriptable without silently approving beyond the policy.

## Requirements

### Requirement: Print mode contract

`lunate -p "<prompt>"` SHALL run one prompt to completion without any interactive prompt. In default mode exactly the final answer — the text of the last assistant message with content — SHALL be written to stdout, written once at the end; all diagnostics SHALL go to stderr, so redirecting stdout captures a clean answer. With `--json` every event of the run SHALL be written to stdout as one JSON object per line in arrival order, reasoning events included (`reasoning_start`, `reasoning_message_content`, `reasoning_end`), with the same stamped fields as the event records (`type`, `runId`, `sessionId`, `parentRunId`, `source` when non-default) plus type-specific fields; `tool_call_result` SHALL carry the tool's detail record as a JSON element. Exit codes SHALL be: 0 for a run that finished with the `stop` reason, 1 for a run error or a failure before a clean finish, 2 for `length` and `step_limit` finishes, 3 for a `cost_limit` finish, 4 for a `time_limit` finish, and 130 when cancelled. Usage errors (missing prompt, unknown flags) SHALL exit 2 with a message on stderr and nothing on stdout. A startup configuration refusal — an explicitly enabled optional tool that cannot be offered — SHALL exit 2 with its message on stderr before any model request.

`--max-cost <usd>` and `--max-time <duration>` SHALL set the run's cost and wall-clock limits for
that invocation, overriding the corresponding settings. `--max-time` SHALL accept integer seconds or
a suffix (`s`, `m`, `h`). `--max-steps <n>` SHALL set the run's step ceiling for that invocation,
overriding the `maxSteps` setting (default 50); a missing, non-integer, zero or negative value SHALL
be a usage error (exit 2). `--allow-unpriced` SHALL permit a run with a cost limit and a model the
catalog cannot price. A cost limit on an unpriced model without that flag SHALL be a launch refusal
(exit 2) naming the model and the flag, before any model request.

#### Scenario: The final answer is the only thing on stdout

- **GIVEN** a scripted run that calls tools and streams several assistant messages
- **WHEN** print mode runs without `--json`
- **THEN** stdout is exactly the final assistant message text and diagnostics (if any) are on stderr

#### Scenario: JSON mode emits the whole stream

- **GIVEN** a scripted run with a tool call
- **WHEN** print mode runs with `--json`
- **THEN** stdout is one JSON object per event, in arrival order, each parseable on its own line, with `sessionId` present

#### Scenario: Step limit exits 2

- **GIVEN** a scripted run that reaches the step limit
- **WHEN** print mode finishes
- **THEN** the exit code is 2 and the run's `step_limit_reached` event appears in the JSON stream

#### Scenario: A higher step limit lets the run pass 50 steps

- **GIVEN** a looping scripted run and `--max-steps` above 50
- **WHEN** print mode runs with `--json`
- **THEN** the run performs more than 50 model calls, and its `step_limit_reached` event carries the configured ceiling before `run_finished` with `stopReason: step_limit` and exit 2

#### Scenario: A non-positive step limit is a usage error

- **GIVEN** `--max-steps` with a missing value, a non-integer, zero or a negative number
- **WHEN** the invocation is parsed
- **THEN** it exits 2 with a message on stderr and nothing on stdout, and no model request is made

#### Scenario: Cost limit exits 3

- **GIVEN** a scripted run that reaches `--max-cost`
- **WHEN** print mode finishes
- **THEN** the exit code is 3, stderr names the cost limit and the spend reached, and `cost_limit_reached` appears in the JSON stream

#### Scenario: Time limit exits 4

- **GIVEN** a scripted run that reaches `--max-time`
- **WHEN** print mode finishes
- **THEN** the exit code is 4, stderr names the time limit and the elapsed time reached, and `time_limit_reached` appears in the JSON stream

#### Scenario: An unpriced model refuses a cost limit

- **GIVEN** `--max-cost` and a model with no catalog price
- **WHEN** print mode starts without `--allow-unpriced`
- **THEN** it exits 2, names the model and `--allow-unpriced` on stderr, makes no model request, and writes nothing to stdout

#### Scenario: Missing prompt is a usage error

- **GIVEN** no prompt argument
- **WHEN** `-p` is passed alone
- **THEN** exit code 2, usage text on stderr, nothing on stdout

#### Scenario: Reasoning events appear in the JSON stream

- **GIVEN** a scripted run whose model streams reasoning
- **WHEN** print mode runs with `--json`
- **THEN** `reasoning_start`, `reasoning_message_content` and `reasoning_end` objects appear in arrival order like every other event

#### Scenario: The skills notice and the truncation warning stay on stderr

- **GIVEN** a trusted print run whose skill pack measures above the soft threshold and includes one skill whose description exceeds 1,024 characters
- **WHEN** print mode runs without `--json`
- **THEN** the skills-index notice and the description-truncation warning each appear on stderr as `lunate: skills: …` lines, stdout carries only the final assistant answer, and stdout contains no skills line

#### Scenario: An explicit optional tool that cannot be offered refuses the startup

- **GIVEN** a settings file whose `tools.extra` names `semantic_search` and a `usages.embeddings` profile that cannot bind
- **WHEN** print mode starts
- **THEN** it exits 2 with the embeddings-profile message on stderr, makes no model request, and the run does not start with the tool silently missing

### Requirement: Non-interactive tool approval

Print mode SHALL never approve silently beyond the resolved policy: the run SHALL carry a non-interactive approver that maps the `approval` setting onto tool risk — `ask` (default) allows read-only tools and denies file writes and commands; `auto-edit` also allows file writes and edits and denies commands; the per-run `--yolo` flag allows everything. The setting SHALL never accept `yolo`. A denied call SHALL become an error tool result the model can read, and SHALL produce one diagnostic line on stderr naming the tool and the policy. The interactive tracked-file refinement of the `ask` level lands with the approval flow; print mode's approximation SHALL be documented.

#### Scenario: Ask denies a write

- **GIVEN** approval `ask` and a scripted run that tries to write a file
- **WHEN** the write tool call executes
- **THEN** it is denied with an error result, the file is untouched, and stderr names the tool and policy

#### Scenario: Auto-edit allows edits and denies commands

- **GIVEN** approval `auto-edit` and a scripted run that edits a file and then runs a command
- **WHEN** the run proceeds
- **THEN** the edit executes and the command is denied unless `--yolo` was passed

#### Scenario: Yolo allows everything

- **GIVEN** `--yolo`
- **WHEN** a scripted run writes and runs commands
- **THEN** both execute and no approval denial occurs

#### Scenario: Yolo cannot be saved

- **GIVEN** a settings file with `"approval": "yolo"`
- **WHEN** settings are resolved
- **THEN** validation fails with an error saying yolo is per-run only

### Requirement: Cache usage in JSON output

With `--json`, a `usage_updated` object SHALL carry the provider's prompt-cache counts alongside the existing `usage` object: `cacheReadTokens` from `UsageDetails.CachedInputTokenCount` and `cacheWriteTokens` from `UsageDetails.AdditionalCounts["CacheCreationInputTokens"]`, each emitted only when the provider reported a positive count. A reported zero SHALL be treated as unknown and omitted, and the two counts SHALL never be synthetic zeros. The `usage` object itself SHALL keep its existing shape.

#### Scenario: A usage event carries both counts

- **GIVEN** a run whose provider reports `CachedInputTokenCount = 1200` and a cache creation count of `300`
- **WHEN** print mode runs with `--json`
- **THEN** its `usage_updated` line has `cacheReadTokens: 1200` and `cacheWriteTokens: 300` next to the unchanged `usage` object

#### Scenario: Unknown counts are absent

- **GIVEN** a provider that reports only input and output tokens
- **WHEN** print mode runs with `--json`
- **THEN** the `usage_updated` line has neither cache field

#### Scenario: A reported zero is treated as unknown

- **GIVEN** a provider that reports `CachedInputTokenCount = 0` and a cache creation count of `0`
- **WHEN** print mode runs with `--json`
- **THEN** the `usage_updated` line has neither cache field, while the nested raw `usage` object still carries the provider's `cachedInputTokenCount: 0`

#### Scenario: The default output is unchanged

- **GIVEN** print mode without `--json`
- **WHEN** a run reports cache counts
- **THEN** stdout still carries only the final assistant text

### Requirement: Cost in JSON output

With `--json`, a `usage_updated` object SHALL carry a numeric `costUsd` when the record's model is in the catalog and every token lane with a positive count has a known price. The record's model id SHALL be resolved in the scope of the provider the run selected before it is priced: the id a provider echoes on the wire is priced as that provider's own catalog entry when the entry's wire id matches, and an id that names no entry, or whose bare wire id several presets serve outside that scope, SHALL be treated as unknown rather than guessed. The value SHALL be the record's cost in US dollars, computed with `decimal` and invariant arithmetic. A record whose model is unknown or unpriced SHALL omit the field rather than emit `0`; a zero-token priced record MAY carry `0`. The existing `usage` object and the cache fields SHALL keep their shape. The field SHALL be absent from the non-JSON output, which still carries only the final answer on stdout.

#### Scenario: A priced record carries its cost

- **GIVEN** a `usage_updated` record for a priced model with input, output and cache tokens
- **WHEN** `--json` serializes it
- **THEN** the line carries `costUsd` beside the unchanged `usage` object

#### Scenario: An unpriced model omits the field

- **GIVEN** a `usage_updated` record whose model has no pricing
- **WHEN** `--json` serializes it
- **THEN** the line has no `costUsd` field

#### Scenario: An unknown cache rate suppresses a used lane's cost

- **GIVEN** a record with positive cache-read tokens and no cache-read rate
- **WHEN** `--json` serializes it
- **THEN** the line has no `costUsd` field

#### Scenario: The default output is unchanged

- **GIVEN** print mode without `--json`
- **WHEN** a run reports priced usage
- **THEN** stdout still carries only the final assistant text and no cost field

#### Scenario: A provider's wire id prices as the selected preset

- **GIVEN** a run whose selected model has a catalog id different from its wire id, a second preset serving the same wire id at another price, and a `usage_updated` record naming only that wire id
- **WHEN** `--json` serializes the record
- **THEN** the line carries `costUsd` computed from the selected preset's prices

#### Scenario: A wire id outside the selected provider stays unpriced

- **GIVEN** a `usage_updated` record naming a bare wire id that no entry of the selected provider serves and that several other presets serve
- **WHEN** `--json` serializes the record
- **THEN** the line has no `costUsd` field

### Requirement: Questions do not block without a user

Print mode and unattended runs SHALL return `unanswered: no user present` from `ask_user` immediately when no user-interaction mechanism is available. MCP form elicitation in those runs SHALL be cancelled immediately and its enclosing tool result SHALL carry the same unanswered outcome. The result SHALL direct the model to continue on an explicitly stated assumption and SHALL NOT wait for input. Print mode's normal stdout contract SHALL remain unchanged; ACP SHALL use its own advertised non-approval input mechanism when available and otherwise use the same immediate unanswered result.

#### Scenario: Print mode continues immediately on an assumption

- **GIVEN** a print-mode run whose model calls `ask_user`
- **WHEN** no user is present
- **THEN** the tool immediately returns `unanswered: no user present`, tells the model to state its assumption and continue, and the run does not block

#### Scenario: Unattended execution never waits for a response

- **GIVEN** an unattended run with an `ask_user` call
- **WHEN** there is no configured user-input mechanism
- **THEN** the tool immediately returns `unanswered: no user present` and continues without reading stdin

#### Scenario: MCP elicitation is cancelled when unattended

- **GIVEN** a print-mode MCP tool call whose server requests form elicitation
- **WHEN** no user-input mechanism is available
- **THEN** the MCP request is cancelled immediately, its tool result records `unanswered: no user present`, and the model can state an assumption and continue without reading stdin

#### Scenario: Print output remains clean

- **GIVEN** a print-mode run that calls `ask_user`
- **WHEN** it completes without JSON event output
- **THEN** stdout contains only the final assistant answer and the unanswered result is not printed as a diagnostic

### Requirement: End-of-options marker

The launch arguments SHALL accept `--` as the end-of-options marker, in print mode and with
`--json` as in every other mode. Every token after the marker SHALL be a positional argument and
SHALL never be read as an option, so `lunate -p -- "--not-a-flag"` SHALL send the prompt
`--not-a-flag`. Only the first `--` SHALL be the marker; a later `--` SHALL be an ordinary positional
argument, and a token before the marker SHALL stay positional. A `--` with no prompt after it SHALL
be the usual missing-prompt usage error (exit 2), and a positional argument in interactive mode SHALL
stay the existing usage error. A token after the marker SHALL NOT reach the pre-dispatch scans for
`--acp` or `--no-extensions`, so a prompt that contains one of them cannot change the mode.

#### Scenario: A prompt that starts with a dash after the marker

- **GIVEN** `-p`, or `-p --json`, with `--` and then `--not-a-flag`
- **WHEN** the invocation is parsed
- **THEN** the prompt is exactly `--not-a-flag`, no usage error is raised, and the run sends it

#### Scenario: The marker without a prompt

- **GIVEN** `-p --` with no token after the marker
- **WHEN** the invocation is parsed
- **THEN** it exits 2 with the missing-prompt usage message on stderr and nothing on stdout

#### Scenario: A second marker is part of the prompt

- **GIVEN** `-p -- --`
- **WHEN** the invocation is parsed
- **THEN** the prompt is `--`

#### Scenario: A mode flag after the marker is a prompt

- **GIVEN** `-p -- "--acp"`
- **WHEN** the invocation runs
- **THEN** print mode runs with the prompt `--acp` instead of starting ACP mode

### Requirement: Caller-chosen session id

Print mode SHALL accept `--session-id <id>`. It SHALL resolve `<id>.jsonl` in the working
directory's session directory: when that file exists it SHALL load it and continue its history, and
when it does not it SHALL create a session whose header id is `<id>`, recording the launch prompt
directives as a fresh run does. The chosen id SHALL be the run's session id, so `run_started` and
`run_finished` SHALL carry it as `sessionId`, and the invocation SHALL pass `--session-id <id>` on
the process command line. An id outside the session id grammar — 1 to 128 characters from `A-Z`,
`a-z`, `0-9`, `.`, `_` and `-`, starting with a letter or digit and without `..` — SHALL be a usage
error (exit 2) naming the flag and the value, before any model request. `--session-id` SHALL be
mutually exclusive with `--session`, `--continue` and `--no-session`, refused as a usage error
naming both flags. A session that cannot be loaded or created SHALL exit 2 naming the id, like the
other print-mode selection failures.

#### Scenario: A run creates the named session

- **GIVEN** a session directory with no `<id>.jsonl`
- **WHEN** `lunate -p --session-id <id> "hi"` runs
- **THEN** `<id>.jsonl` exists with `<id>` as its header id, `run_started` and `run_finished` carry
  `sessionId: <id>`, and the process command line contains `--session-id <id>`

#### Scenario: The same id continues its session

- **GIVEN** a session file `<id>.jsonl` with recorded history
- **WHEN** print mode runs again with `--session-id <id>`
- **THEN** that file loads, the first request carries the recorded history, and no second session
  file is created

#### Scenario: An id outside the grammar is a usage error

- **GIVEN** `--session-id` with an id that has a path separator, `..`, a leading `.`, a character
  outside the grammar or no value
- **WHEN** the invocation is parsed
- **THEN** it exits 2 with a message naming `--session-id` and the value, writes nothing to stdout,
  and makes no model request

#### Scenario: The id conflicts with the other selection flags

- **GIVEN** `--session-id` together with `--session`, `--continue` or `--no-session`
- **WHEN** the invocation is parsed
- **THEN** it exits 2 naming both flags, starts no session, and writes nothing to stdout

### Requirement: Todo updates in the JSON stream

With `--json`, each successful `todo` call SHALL add one `todo_updated` line to the stream, carrying the complete list as an `items` array whose entries have `text` and a `status` of `pending`, `in_progress` or `done`. The line SHALL follow the existing stamped envelope (`type`, `runId`, and `sessionId` when the run has a session). A call refused by the tool SHALL emit no `todo_updated` line, and the default non-JSON print output SHALL remain exactly the final assistant answer.

#### Scenario: One line per update carries the full list

- **GIVEN** a print run whose model calls `todo` twice
- **WHEN** it runs with `--json`
- **THEN** the stream carries two `todo_updated` lines in call order, each with the complete list that call sent

#### Scenario: A refused update is not in the stream

- **GIVEN** a print run whose model sends two `in_progress` items
- **WHEN** it runs with `--json`
- **THEN** no `todo_updated` line appears for that call and the tool result is an error

#### Scenario: Default output stays the answer

- **GIVEN** a print run whose model calls `todo` and then answers
- **WHEN** it runs without `--json`
- **THEN** stdout carries only the final assistant answer

### Requirement: Startup warnings reach the stream and stderr

With `--json`, every warning print mode emits before the run starts SHALL be written twice: once to
stderr as the `lunate: <message>` line every mode writes, and once to stdout as one JSON object of
its own, `{"type":"warning","message":"<the same message>"}`. The line SHALL be written exactly once
per warning, SHALL be `\n`-terminated like every other stream line, and SHALL appear before
`run_started` because a startup warning precedes the run. It SHALL carry no `runId`, `sessionId`,
`parentRunId` or `source`: it is a host notice, not a run event, so an adapter that keeps the stream
still parses it and the closed `AgentEvent` set and the extension event vocabulary stay unchanged.
Warnings raised after the run starts SHALL stay on stderr only, because the event they concern is
already in the stream, and informational and error notices SHALL stay on stderr. A run without a
startup warning SHALL gain no `warning` line.

#### Scenario: A startup warning appears in the stream and on stderr

- **GIVEN** a JSON print run whose configuration produces a startup warning before the run starts
- **WHEN** the run writes its stream
- **THEN** stderr carries the `lunate: <message>` line and stdout carries exactly one `{"type":"warning","message":"<message>"}` line before `run_started`, and that line has no `runId`

#### Scenario: A clean run gains no warning line

- **GIVEN** a JSON print run whose configuration is clean
- **WHEN** the run writes its stream
- **THEN** no line in the stream has type `warning`

#### Scenario: A warning after the run starts stays off the stream

- **GIVEN** a JSON print run that retries a provider request
- **WHEN** the retry notice is emitted
- **THEN** stderr carries the retry line and the stream carries the `retrying` event, with no `warning` line for it
