## ADDED Requirements

### Requirement: Print mode offers no tool that needs a person

A `-p` run SHALL NOT offer a tool that only a person can answer, watch or grant: `ask_user`, `todo`,
`web_search` and `web_fetch` SHALL NOT be registered in the run's tool registry, so none of them is
declared to the model and none is callable from the run. A tool whose model-facing name begins with
`web_` from any source SHALL be withheld the same way. A provider-native web search SHALL NOT be
declared either, because the local `web_search` it replaces is absent.

The tool withholding SHALL NOT depend on a setting. The composed prompt SHALL carry the `print` mode
overlay section when the `printOverlay` settings row enables the layer (the composition itself is
`agent-loop`'s): it SHALL tell the model that the run is unattended — no person can answer a
question, no one sees a todo list, and there is no web access — that it decides on its own and
states any assumption it makes in one line, and where it stops: a fix is verified when the targeted
test that reproduces the issue passes first and the tests covering the files the model changed pass
after it, and where the repository's full suite cannot run the targeted test is the verification; it
then answers briefly and stops, and does not keep reading, re-running tests or polishing after that.
The layer SHALL merge off by default, so a print run without the row composes the base prompt alone
while still withholding the tools below.

The tool selection SHALL still narrow the set — `--tools` names a subset of what the mode offers —
and SHALL NOT widen it: a `--tools` entry naming a withheld tool SHALL be the usual usage error
naming the unknown name and the available ones. A call the model invents for a withheld name SHALL
be the loop's teaching unknown-tool result, and the run SHALL continue and finish normally.

#### Scenario: The unattended tools are not offered

- **GIVEN** a print run with `printOverlay` on
- **WHEN** the first model request is composed
- **THEN** the declared tools contain none of `ask_user`, `todo`, `web_search` and `web_fetch`, and
  the prompt carries the `print` overlay section saying the run is unattended and where to stop

#### Scenario: The withheld set needs no setting

- **GIVEN** a print run with no `printOverlay` row
- **WHEN** the first model request is composed
- **THEN** the declared tools still contain none of `ask_user`, `todo`, `web_search` and `web_fetch`,
  and the prompt is the base composition with no overlay section

#### Scenario: An invented call is refused and the run continues

- **GIVEN** a print run whose scripted model calls `ask_user`, then answers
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

## REMOVED Requirements

### Requirement: Questions do not block without a user

**Reason**: A print run no longer offers `ask_user`, so the requirement's print-mode premise — a print-mode run whose model calls the tool and receives the no-user result — no longer exists. The no-user result itself is still required for every unattended run that does offer the tool, and MCP form elicitation in a print run still needs its immediate cancellation; both are restated in `Unattended runs never block on a question` below.

**Migration**: Nothing changes for an unattended run that offers `ask_user` (ACP without an input mechanism) or for an MCP server's form elicitation in a print run. A print-mode model that calls `ask_user` now receives the loop's unknown-tool result and continues, instead of an unanswered question result.

### Requirement: Todo updates in the JSON stream

**Reason**: A print run no longer offers the `todo` tool, so a `todo_updated` line cannot occur in its stream; the event keeps its place in `agent-events` for the frontends that do offer the tool.

**Migration**: A script that reads `todo_updated` from `lunate -p --json` sees no such line. The tool is a plan for a person watching it run, and print mode has nobody to show it to; use an interactive session when the plan is part of the output.
