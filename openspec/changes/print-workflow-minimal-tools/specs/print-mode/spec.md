## MODIFIED Requirements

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
