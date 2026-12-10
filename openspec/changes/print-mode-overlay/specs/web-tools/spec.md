## MODIFIED Requirements

### Requirement: Web tool approval

`web_search` and `web_fetch` SHALL each declare `ToolRisk.Execute`, so the approval path is the same
as `bash`: the interactive panel asks once per call (unless the session grant covers the tool), ACP
asks its client, and an unattended run that offers them declines the call unless its approver was
built with the explicit yolo flag. A declined call SHALL produce an instructing error result the
model can read, and the tool SHALL NOT issue a request in that case. A print (`-p`) run SHALL NOT
offer either tool at all (`print-mode` owns that set), so no web approval decision arises there and
the yolo approver's web allowance is a seam rule with no print-mode call to exercise it.

#### Scenario: Unattended runs decline the web tools

- **GIVEN** an unattended run that offers `web_search` and `web_fetch` under the default `ask`
  policy or `auto-edit`
- **WHEN** the model calls one of them
- **THEN** the call is declined before execution and the result tells the model the tool was not run

#### Scenario: The interactive panel asks per call

- **GIVEN** an interactive session with no session grant for `web_fetch`
- **WHEN** the model calls `web_fetch`
- **THEN** the approval request names `web_fetch` and its URL before the request is sent

#### Scenario: An explicit yolo run allows the web tools

- **GIVEN** a non-interactive approver built with the explicit yolo flag and a `web_fetch` call
- **WHEN** the approval path evaluates the call
- **THEN** the call is allowed and the tool can run, and a print run — which offers no web tool — reaches no such decision

### Requirement: Provider-native web search behind an explicit opt-in

A chat model SHALL declare provider-native search by carrying `web_search` in its capability
features, layered from the catalog, provider discovery and the user's profile override like every
other capability fact. When `tools.nativeSearch` is on **and** the chat model of the request declares
the `web_search` feature **and** the run's tool selection offers `web_search` (no selection, or a
selection naming it), the request SHALL declare the provider's built-in search — the Microsoft
Extensions.AI `HostedWebSearchTool` or an equivalent hosted marker — and SHALL NOT declare the local
`web_search` tool as a callable function. The local tool SHALL remain registered wherever the mode
offers it, as the core tool set requires, but it SHALL not be offered to the model for that request.
A mode whose tool set withholds the local `web_search` — the print (`-p`) overlay — SHALL declare
neither the local function nor the provider's built-in search, because the declaration is gated on
the local tool being offered.

Without the opt-in, or with a chat model whose capability facts do not declare `web_search`,
behaviour SHALL be unchanged: the local `web_search` tool is declared and no native search is
requested. A run's tool selection SHALL still govern the decision, so the native search is declared
only when the local tool would have been offered.

The native search SHALL remain part of the chat call. It SHALL NOT add a model usage, a `/cost` lane,
a session-format entry or a settings usage value; the chat call's usage and attribution SHALL be
unchanged, and the local `tools.webSearch` backend settings SHALL keep applying only when the local
tool runs. No network is required to prove the declaration: a stub chat client observes the request
options.

#### Scenario: The opt-in and a declaring model declare the provider's search

- **GIVEN** a chat model whose capability features include `web_search` and `tools.nativeSearch` set
  to `true`
- **WHEN** the harness builds the request
- **THEN** the request carries the provider's built-in search and declares no local `web_search`
  function

#### Scenario: Without the opt-in the local tool is offered

- **GIVEN** a chat model whose capability features include `web_search` and `tools.nativeSearch`
  unset
- **WHEN** the harness builds the request
- **THEN** the request declares the local `web_search` function and carries no built-in search

#### Scenario: A model that does not declare the feature keeps the local tool

- **GIVEN** a chat model whose capability features omit `web_search` and `tools.nativeSearch` set to
  `true`
- **WHEN** the harness builds the request
- **THEN** the request declares the local `web_search` function and carries no built-in search

#### Scenario: The tool selection still governs

- **GIVEN** a declaring model, the opt-in set, and a tool selection that does not name
  `web_search`
- **WHEN** the harness builds the request
- **THEN** the request carries neither the built-in search nor the local `web_search` function

#### Scenario: A mode that withholds the local tool declares no native search

- **GIVEN** a declaring chat model with the opt-in set and a print run, whose overlay withholds
  `web_search`
- **WHEN** the harness builds the request
- **THEN** the request carries neither the provider's built-in search nor a local `web_search`
  function

#### Scenario: Billing and attribution stay on the chat call

- **GIVEN** a run on a declaring chat model with the opt-in set and a provider usage report
- **WHEN** the run finishes
- **THEN** the usage is attributed to the `chat` call as before, with no separate native-search
  usage, cost lane or session entry

## ADDED Requirements

### Requirement: A withheld web tool is not composed from another source

The web tools a mode withholds SHALL be withheld from every source composed into that run: an
extension tool whose model-facing name begins with `web_` SHALL NOT be registered in a print (`-p`)
run either, so a source cannot re-introduce the open-world call the mode removed. (An MCP tool
travels namespaced as `<server>__<tool>`, so it can never take a web tool's top-level name.) The
withholding SHALL be silent like any other composition skip — no diagnostic is needed for a tool the
mode does not offer — and SHALL NOT affect an interactive session or ACP, which compose the
extension's tool as before.

#### Scenario: An extension web tool is withheld from a print run

- **GIVEN** an extension contributing a tool named `web_lookup` and a print run with that extension
  loaded
- **WHEN** the run's registry is composed
- **THEN** the registry holds no `web_`-prefixed tool and the model is not offered `web_lookup`

#### Scenario: The same extension's tool reaches an interactive session

- **GIVEN** the same extension and an interactive session
- **WHEN** the session's registry is composed
- **THEN** the registry holds `web_lookup` and the model is offered it
