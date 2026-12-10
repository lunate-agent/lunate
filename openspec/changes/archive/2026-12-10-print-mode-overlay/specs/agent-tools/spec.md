## MODIFIED Requirements

### Requirement: Todo planning tool

The core tool set SHALL include a `todo` tool that lets the model record and replace one short plan for the current session. Its arguments SHALL be one object with an `items` array; each item SHALL carry a non-empty `text` and a `status` of `pending`, `in_progress` or `done`. A call SHALL replace the whole previous list, an empty array SHALL clear the list, and the list SHALL hold at most 20 items. At most one item SHALL be `in_progress`; a second one SHALL be refused with an actionable error telling the model to mark exactly one item in progress. An item with no text, an unknown status, more than 20 items, or an unknown argument SHALL be refused with an error naming what failed and what to send instead. A successful call SHALL return a short model-facing summary of the item counts and SHALL emit one `TodoUpdated` event carrying the complete new list. The tool SHALL be read-only, SHALL require no approval, and SHALL be registered beside the core file and bash tools in every harness that offers the mode's interactive tool set — the interactive session and ACP — and in their child runs. A print (`-p`) run SHALL withhold it: the plan exists to be watched, and nobody watches a print run (`print-mode` owns that set).

#### Scenario: A call creates the list

- **GIVEN** a session with no todo list
- **WHEN** the model calls `todo` with three items, one of them `in_progress`
- **THEN** the call succeeds, its result names the item counts, and one `TodoUpdated` event carries all three items

#### Scenario: A second call replaces the whole list

- **GIVEN** a todo list from an earlier call
- **WHEN** the model calls `todo` with a different list
- **THEN** the new list replaces the old one in the event, and no item from the old list remains

#### Scenario: More than one item in progress is refused

- **GIVEN** two items marked `in_progress`
- **WHEN** the model calls `todo`
- **THEN** the call is an error naming the one-in-progress rule, no `TodoUpdated` event is emitted, and the previous list stays current

#### Scenario: An empty list clears the plan

- **GIVEN** a todo list with items
- **WHEN** the model calls `todo` with an empty `items` array
- **THEN** the call succeeds, emits an empty `TodoUpdated` list, and the live area stops showing a plan

#### Scenario: Invalid items are refused with guidance

- **GIVEN** an item with blank text, an unknown status, or a list longer than 20 items
- **WHEN** the model calls `todo`
- **THEN** the call is an error that names the offending item and the accepted shape, and no list is emitted

#### Scenario: The tool needs no approval

- **GIVEN** the default `ask` approval policy
- **WHEN** the model calls `todo`
- **THEN** the call runs without an approval prompt and changes no workspace file

#### Scenario: A print run has no todo tool

- **GIVEN** a print run and an interactive session composed from the same workspace and settings
- **WHEN** each registry is read
- **THEN** the interactive session holds `todo` and the print run's registry does not, so a print model's call to it is the loop's unknown-tool error

### Requirement: Ask the user for a decision

The harness SHALL expose an `ask_user` tool for decisions that belong to the user wherever the mode can present a question — the interactive session and ACP — and SHALL withhold it from a print (`-p`) run, which has nobody to ask (`print-mode` owns that set). Its hand-authored schema SHALL accept 1–4 questions, each with a short header, 2–4 options whose labels have one-line descriptions, single- or multi-select mode, at most one optional recommended option, and a free-text response path. The question fields SHALL map to the MCP form-elicitation model (`message` plus a flat `requestedSchema` object of primitive fields and enum choices) without private protocol extensions, so both inputs use the same normalized question interaction. A recommended option SHALL be first and visibly marked, but SHALL NOT be treated as an answer until the user submits it. The result SHALL preserve each question's chosen option label or labels and any entered text; it SHALL distinguish an answered response from a skipped or unavailable one.

#### Scenario: A user answers several questions with labels and text

- **GIVEN** the model asks two valid questions, one single-select and one multi-select
- **WHEN** the user chooses labels and adds free text to either answer
- **THEN** the result associates the chosen labels and text with their question headers

#### Scenario: A recommended option is displayed first without being accepted

- **GIVEN** one option is marked recommended
- **WHEN** the question is presented
- **THEN** that option is first and marked recommended, and the result remains unanswered until submission

#### Scenario: Free text is available with selected options

- **GIVEN** a question with labelled options
- **WHEN** the user supplies custom text, with or without selecting options
- **THEN** the result includes the text and any selected labels without substituting one for the other

#### Scenario: Invalid question counts and option counts are rejected

- **GIVEN** a request with no questions, more than four questions, fewer than two options, or more than four options
- **WHEN** `ask_user` is called
- **THEN** it returns an instructing tool error and presents no prompt

#### Scenario: A print run has no question tool

- **GIVEN** a print run
- **WHEN** its registry is read and its model calls `ask_user`
- **THEN** the registry holds no `ask_user` and the call is the loop's unknown-tool error, not a question

### Requirement: Core web tools

`Lunate.Coding`'s core tool set SHALL include `web_search` and `web_fetch` beside `read`, `write`,
`edit`, `bash` and `todo`: every harness built by the factory for the interactive session or ACP registers both,
both SHALL declare `ToolRisk.Execute`, their schemas SHALL be hand-written JSON like every other tool,
and the run's tool filter SHALL select or drop them by name exactly as it does for `bash`. A print
(`-p`) run SHALL withhold both: a headless run has no person to approve an open-world call and no
network budget to justify it (`print-mode` owns that set). The optional
`tools.extra` list SHALL keep refusing a core name, now including the two web names, so an optional
entry can never shadow a web tool.

#### Scenario: The core set includes the web tools

- **GIVEN** a harness built without optional tools for an interactive session or ACP
- **WHEN** its registry is read
- **THEN** it holds `read`, `write`, `edit`, `bash`, `todo`, `web_search` and `web_fetch`, in that
  order, and both web tools declare `Execute` risk

#### Scenario: The tool filter can drop a web tool

- **GIVEN** a core registry and a run whose tool selection is `read` and `web_fetch`
- **WHEN** the filter is applied
- **THEN** only those two tools remain

#### Scenario: An optional entry cannot name a web tool

- **GIVEN** `tools.extra` set to `["web_search"]`
- **WHEN** the settings are validated or the harness is built
- **THEN** the entry is refused as a core tool name and no duplicate is registered

#### Scenario: A print run has no web tools

- **GIVEN** a print run built from the same workspace and settings as an interactive session
- **WHEN** each registry is read
- **THEN** the print run holds neither `web_search` nor `web_fetch` and the interactive session holds both
