# Spec delta — turn-meter

## ADDED Requirements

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
SHALL be the `profiles.<id>.promptClass` of the chat profile the run actually selected — including
a profile selected by `--model` or by the routing consumer — or `standard` when that profile names
none, so a class row reaches a production run and a run that selected another profile does not take
the configured chat usage's class. Its mode axis SHALL match the mode the run launched in.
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

### Requirement: Prompt class selection

A model profile SHALL accept `profiles.<id>.promptClass`, whose value SHALL be one of `frontier`,
`standard` and `small`; any other value SHALL be rejected at load naming the key and the three
accepted values. The key SHALL be accepted at both the user and the project scope, so a project
layer may set or override the class for its profiles. A profile without the key SHALL resolve as
`standard`, ADR-0048 decision 3's unknown-model default, and the settings reference SHALL list the
key with that default.

The run's prompt class SHALL be the `promptClass` of the chat profile the run actually selected —
the profile the frontend resolved for the run, including a profile selected by `--model` or by the
routing consumer — and `standard` when that profile names none or when no selected profile carries
one. Every frontend SHALL resolve that class from the profile it selected and hand it to the meter,
never from a usage read beside the selection, so a `meter.overlays` row whose `class` axis matches
the run's class applies to a real run rather than only to an injected test table, and a run that
selected another profile does not take the configured `usages.chat` profile's class.

#### Scenario: A profile's prompt class resolves the meter's class

- **GIVEN** a settings file whose selected chat profile names `promptClass` `small`
- **WHEN** a run on that profile resolves its meter
- **THEN** a `meter.overlays` row naming `class: "small"` applies, and a row naming `frontier` does
  not

#### Scenario: Another selected profile's class wins over the chat usage

- **GIVEN** a settings file whose `usages.chat` names a `frontier` profile and whose second profile
  names `small`
- **WHEN** a run selects the second profile (by `--model` or by a routing selection) and resolves
  its meter
- **THEN** a `meter.overlays` row naming `class: "small"` applies, and a row naming `frontier` does
  not

#### Scenario: A profile without a class is standard

- **GIVEN** a settings file whose selected chat profile has no `promptClass`
- **WHEN** the run's class is resolved
- **THEN** it is `standard`

#### Scenario: An unknown prompt class is refused by its key

- **GIVEN** a settings file with `"profiles": { "main": { "promptClass": "huge" } }`
- **WHEN** settings are resolved
- **THEN** one error names `profiles.main.promptClass` and the accepted values, and no settings are
  applied

#### Scenario: A project profile may override the class

- **GIVEN** a project settings file whose profile sets `promptClass` over a user profile
- **WHEN** settings resolve with that project file
- **THEN** the project's class is the profile's effective class
