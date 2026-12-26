# print-mode Specification

## Purpose
Print mode is the non-interactive frontend: it runs one prompt to completion and exits with a clean contract — the final answer on stdout, the full event stream as JSON lines with `--json`, diagnostics on stderr, and semantic exit codes. Because nobody can be asked for approval, it maps the resolved approval policy onto tool risk deterministically (`--yolo` is the per-run escape hatch), so unattended runs are scriptable without silently approving beyond the policy.

## Requirements

### Requirement: Print mode contract

`lunate -p "<prompt>"` SHALL run one prompt to completion without any interactive prompt. In default mode exactly the final answer — the text of the last assistant message with content — SHALL be written to stdout, written once at the end; all diagnostics SHALL go to stderr, so redirecting stdout captures a clean answer. With `--json` every event of the run SHALL be written to stdout as one JSON object per line in arrival order, reasoning events included (`reasoning_start`, `reasoning_message_content`, `reasoning_end`), with the same stamped fields as the event records (`type`, `runId`, `timestamp`, `sessionId`, `parentRunId`, `source` when non-default) plus type-specific fields; every line, including the startup `warning` line, SHALL carry `timestamp`; `tool_call_result` SHALL carry the tool's detail record as a JSON element. Exit codes SHALL be: 0 for a run that finished with the `stop` reason, 1 for a run error or a failure before a clean finish, 2 for `length` and `step_limit` finishes, 3 for a `cost_limit` finish, 4 for a `time_limit` finish, and 130 when cancelled. Usage errors (missing prompt, unknown flags) SHALL exit 2 with a message on stderr and nothing on stdout. A startup configuration refusal — an explicitly enabled optional tool that cannot be offered — SHALL exit 2 with its message on stderr before any model request.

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

### Requirement: Print mode offers no tool that needs a person

A `-p` run SHALL offer exactly four tools: `read`, `write`, `edit` and `bash` SHALL be the only tools
in the mode's composed registry, so none of `ask_user`, `todo`, `web_search`, `web_fetch`,
`bash_output`, `bash_kill`, `remember`, a configured optional search tool (`grep`, `find`, `ls`,
`semantic_search`), `generate_image`, a Roslyn `cs_*` tool, an extension-provided tool or an
MCP-provided tool SHALL be declared to the model or callable from the run. A tool whose model-facing
name begins with `web_` from any source SHALL be withheld the same way. A provider-native web search
SHALL NOT be declared either, because the local `web_search` it replaces is absent. The table SHALL be
an allowlist rather than a list of names to deny, so a tool that arrives later — a new built-in, or
one an extension or an MCP server contributes — is withheld until the table names it.

The decision layer's `decide` SHALL be withheld too: a configured `decision` usage profile and
`decisions.tool: on` still run the mode's approval and routing decisions, but the information-only
tool is outside the four and SHALL NOT be declared to the model or added by the harness. `--tools`
cannot add it back either.

The tool withholding SHALL NOT depend on a setting. Every count above is the mode's own: it SHALL
apply whether or not `printOverlay` is on. A configured optional tool SHALL still be resolved and
validated the way the mode resolves it today — a named `semantic_search` without a bindable
`usages.embeddings` profile SHALL still refuse the startup — before the mode withholds it from the
model.

The composed prompt SHALL carry the `print` mode overlay section when the `printOverlay` settings row
enables the layer (the composition itself is `agent-loop`'s): it SHALL tell the model that the run is
unattended — no person can answer a question, no one sees a todo list, and there is no web access —
that it decides on its own and states any assumption it makes in one line, and the workflow it
follows, in four steps and in this order: **reproduce** the problem first by running the command or the
test that fails and reading its output; then **fix** it with the smallest change that addresses what
it reproduced; then **verify** with the targeted test that reproduces the issue and then the tests
covering the files it changed, where the repository's full suite cannot run the targeted test is the
verification; then **stop when verified**, answer briefly and stop, without re-reading, re-running
tests for confidence or polishing what already passes.

The layer SHALL merge off by default, so a print run without the row composes the base prompt alone
while still withholding the tools above.

The tool selection SHALL still narrow the set — `--tools` names a subset of what the mode offers —
and SHALL NOT widen it: a `--tools` entry naming a name outside the four SHALL be the usual usage
error naming the unknown name and the available ones. A call the model invents for a withheld name
SHALL be the loop's teaching unknown-tool result, and the run SHALL continue and finish normally.

#### Scenario: The four workflow steps are in the section

- **GIVEN** the `print` overlay section
- **WHEN** its text is read
- **THEN** it states, in order, to reproduce the problem first, to fix it, to verify with the test
  that reproduced it, and to stop when the fix is verified

#### Scenario: The unattended tools are not offered

- **GIVEN** a print run with `printOverlay` on
- **WHEN** the first model request is composed
- **THEN** the declared tools are exactly `read`, `write`, `edit` and `bash`, and the prompt carries
  the `print` overlay section saying the run is unattended and where to stop

#### Scenario: A print run offers exactly the four work tools

- **GIVEN** a print run with `printOverlay` on, no extra configuration, and a repository whose
  `AGENTS.md` carries a rule
- **WHEN** the first model request is composed
- **THEN** the declared tools are exactly `read`, `write`, `edit` and `bash`, the prompt names those
  four, and the prompt carries the `print` overlay section with the four steps in order

#### Scenario: Every withheld tool is named and absent

- **GIVEN** a print run whose settings enable `grep` and `ls` and whose source contributes a
  `web_lookup` tool and an MCP tool named `mcp__docs__search`
- **WHEN** the first model request is composed
- **THEN** the declared tools are exactly `read`, `write`, `edit` and `bash`, and none of `ask_user`,
  `todo`, `web_search`, `web_fetch`, `bash_output`, `bash_kill`, `remember`, `grep`, `ls`,
  `web_lookup` and `mcp__docs__search` is among them

#### Scenario: A configured decide tool is withheld too

- **GIVEN** a print run with a resolved `decision` profile and `decisions.tool: on`
- **WHEN** the first model request is composed
- **THEN** the declared tools are exactly `read`, `write`, `edit` and `bash`, `decide` is not among
  them, and the prompt names only the four

#### Scenario: The withheld set needs no setting

- **GIVEN** a print run with no `printOverlay` row
- **WHEN** the first model request is composed
- **THEN** the declared tools are still exactly `read`, `write`, `edit` and `bash`, and the prompt is
  the base composition with no overlay section

#### Scenario: An invented call is refused and the run continues

- **GIVEN** a print run whose scripted model calls `bash_output`, then answers
- **WHEN** the run finishes
- **THEN** the call's result is the unknown-tool error naming the available tools, the run exits 0,
  and stdout carries only the final assistant answer

#### Scenario: The tool selection cannot add a withheld tool back

- **GIVEN** `-p --tools read,web_search`
- **WHEN** the invocation is composed
- **THEN** it is a usage error naming `web_search` and the tools the mode offers, before any model
  request

#### Scenario: A withheld web tool is never declared natively

- **GIVEN** `tools.nativeSearch` on and a chat model whose capabilities declare the `web_search`
  feature
- **WHEN** a print run composes its first request
- **THEN** the request carries neither the provider's built-in search nor a local `web_search`
  function

### Requirement: Unattended runs never block on a question

An unattended run that offers `ask_user` SHALL return `unanswered: no user present` immediately when no user-interaction mechanism is available, and the result SHALL direct the model to state an assumption and continue. MCP form elicitation in a print run SHALL be cancelled immediately and its enclosing tool result SHALL carry the same unanswered outcome. Nothing SHALL read stdin in either case, and ACP SHALL use its own advertised non-approval input mechanism when it has one.

#### Scenario: An unattended run continues immediately on an assumption

- **GIVEN** an unattended run whose tool set offers `ask_user` and which has no user-interaction mechanism
- **WHEN** the model calls `ask_user`
- **THEN** the tool immediately returns `unanswered: no user present`, tells the model to state its assumption and continue, and the run does not block

#### Scenario: Unattended execution never waits for a response

- **GIVEN** an unattended run with an `ask_user` call
- **WHEN** there is no configured user-input mechanism
- **THEN** the tool immediately returns `unanswered: no user present` and continues without reading stdin

#### Scenario: MCP elicitation is cancelled when unattended

- **GIVEN** a print-mode MCP tool call whose server requests form elicitation
- **WHEN** no user-input mechanism is available
- **THEN** the MCP request is cancelled immediately, its tool result records `unanswered: no user present`, and the model can state an assumption and continue without reading stdin

### Requirement: A token-budget stop is a finished run

When a run's terminal event is `RunFinished` carrying the `token_limit` stop reason — the run
stopped because its configured token budget was exhausted before a model call — print mode SHALL
treat the run as finished, not as a run that never finished. It SHALL write the final answer (the
text of the last assistant message with content) to stdout exactly as it does for the other finish
reasons, SHALL write one diagnostic line to stderr naming the token limit, and SHALL exit 1, the
contract's exit code for a run that failed before a clean finish. The diagnostic SHALL NOT say that
the run ended without a finish event, because one arrived.

The "the run ended without a finish event" diagnostic SHALL be reserved for a stream that carried no
stop reason at all. A `RunFinished` whose reason print mode does not map SHALL be diagnosed with the
reason it carried, so a reason added to the vocabulary later can never be reported as a missing
terminal event.

#### Scenario: A token-budget stop names the limit and keeps the failure exit code

- **GIVEN** a print run whose token budget is exhausted before a model call, so its terminal event is
  `RunFinished` with `token_limit`
- **WHEN** print mode finishes
- **THEN** stderr carries one diagnostic naming the token limit, stdout carries the final answer,
  the exit code is 1, and no diagnostic says the run ended without a finish event

#### Scenario: A missing finish event keeps its own diagnostic

- **GIVEN** a print run whose stream ended without any stop reason
- **WHEN** print mode finishes
- **THEN** stderr carries "the run ended without a finish event." and the exit code is 1

#### Scenario: An unmapped reason is reported as itself

- **GIVEN** a print run whose terminal event carries a stop reason print mode does not map
- **WHEN** print mode finishes
- **THEN** the stderr diagnostic names that reason and never claims that no finish event arrived,
  and the exit code is 1

### Requirement: Trajectory event timestamps

Every line `lunate -p --json` writes SHALL carry a `timestamp` string in ISO-8601 UTC with zero
offset (the session clock's instant, formatted with seven fractional digits), so a trajectory is
comparable with the session record without a conversion. The timestamps SHALL be non-decreasing within the emitted
stream. The startup `warning` line, when present, SHALL carry the same field. A tool call's
`tool_call_start` and `tool_call_end` events SHALL both be present and ordered, with `tool_call_end`
after the tool body has executed, so one call's duration is computable from the trajectory alone.
The trajectory and the session record written by the same run SHALL be stamped from the same clock
and agree within a small tolerance.

#### Scenario: Every trajectory event has a parseable UTC timestamp in order

- **GIVEN** a print-mode run that writes a trajectory with a session attached
- **WHEN** the written trajectory is read line by line
- **THEN** every line has a parseable ISO-8601 UTC `timestamp` with zero offset, and each timestamp is not earlier than the previous line's

#### Scenario: A tool call's duration is computable from the trajectory

- **GIVEN** a trajectory written for a run with a tool call
- **WHEN** the tool call's `tool_call_start` and `tool_call_end` lines are read
- **THEN** both carry timestamps and the start's timestamp is not later than the end's, so subtracting them gives the call's non-negative duration

#### Scenario: Trajectory and session timestamps agree

- **GIVEN** a run that writes both a trajectory and a session record
- **WHEN** the trajectory timestamps are compared with the session record's timestamps
- **THEN** the two sets come from the same clock and agree within a small tolerance

#### Scenario: The startup warning line is stamped too

- **GIVEN** a `--json` run with a startup warning before `run_started`
- **WHEN** the trajectory is read
- **THEN** the `warning` line carries a parseable UTC `timestamp` and its time is not later than `run_started`'s
