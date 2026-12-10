# Spec delta — turn-meter

## ADDED Requirements

### Requirement: Meter settings and overlays

The settings file SHALL accept `meter.enabled`, a boolean (default `true`), `meter.text`, a
non-empty string whose default is
`[meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed}`, and `meter.overlays`, an
object mapping a layer name to one overlay row. The text SHALL accept the placeholders `{steps}`,
`{max}`, `{remaining}`, `{spend}` and `{elapsed}`; any other placeholder SHALL be rejected at load
with an error naming it and listing the accepted placeholders, and an empty or whitespace-only text
SHALL be rejected naming the key; both refusals collect with the file's other problems and apply no
settings.

An overlay row SHALL name `class`, `mode` or both, and MAY set `enabled` and `text`. A row's
`class` SHALL be one of `frontier`, `standard` and `small`, and its `mode` one of `interactive` and
`print`; any other value SHALL be rejected at load naming the key and the accepted values, so a
mistyped axis cannot silently never apply. A row that names neither a class nor a mode SHALL be
rejected, as SHALL a row that changes neither field, and a row's `text` SHALL be validated exactly
like `meter.text`; each refusal names the row's key. Every meter key, the overlay map included, MAY
appear in user settings and in a project settings file alike: whether the meter runs is a layer
effect ADR-0048 decision 2 names, so a project layer may set it. A project's `meter.enabled` and
`meter.text` replace the user's for the field each names, and the project's overlay rows compose
after the user's rows, so a project correction wins for the run it names.

The meter's effective value SHALL be resolved in ADR-0048's composition order: the shipped default,
then a shipped class overlay, then a shipped mode overlay, then the plain keys — the project's
`meter.enabled` and `meter.text` where the project names them, otherwise the user's — then the
user's overlay rows in file order, then the project's overlay rows in file order. A layer that names
a field replaces the earlier value of that field, and a layer that names none leaves it unchanged. A
row's class axis SHALL match only when the run's class is known and equal, so a class row does not
apply before the run's class resolves; its mode axis SHALL match the mode the run launched in. When
the resolved `enabled` is false no meter is composed for the model and no meter segment is shown in
the TUI. The setting is display and context only: it SHALL NOT change tokens, budgets, approvals or
the cost limit, and it SHALL NOT change the session format.

#### Scenario: Missing keys yield the shipped meter

- **GIVEN** a settings file without `meter`
- **WHEN** settings are resolved
- **THEN** the meter is enabled with the default text

#### Scenario: A class overlay switches the meter off

- **GIVEN** a class overlay for `small` that sets `enabled` to false, shipped or from the settings
  file's `meter.overlays`
- **WHEN** the meter resolves for a run of class `small`
- **THEN** the meter is off, while a run of another class keeps the default meter

#### Scenario: A mode overlay changes the text

- **GIVEN** a mode overlay for `print` that sets a text
- **WHEN** the meter resolves for a print-mode run
- **THEN** the resolved text is the overlay's text, for the model's context and for the host's observer

#### Scenario: A settings row changes the meter a run actually receives

- **GIVEN** a settings file whose `meter.overlays` carries a `print` row with its own text
- **WHEN** a print-mode run resolves its harness options
- **THEN** the harness's meter text is the row's text, while an interactive run keeps the shipped text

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

#### Scenario: The on/off switch is independent of the text

- **GIVEN** a settings file with `meter.enabled` false and a custom text
- **WHEN** settings are resolved
- **THEN** the text is kept but the meter is off

#### Scenario: An unknown placeholder is refused with the accepted set

- **GIVEN** a settings file with `"meter": { "text": "steps {used}/{max}" }`
- **WHEN** settings are resolved
- **THEN** one error names `{used}` and the accepted placeholders, and no settings are applied

#### Scenario: Empty meter text is refused

- **GIVEN** a settings file with `"meter": { "text": "   " }`
- **WHEN** settings are resolved
- **THEN** one error names `meter.text` and no settings are applied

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
