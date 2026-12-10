# Spec delta — turn-meter

## ADDED Requirements

### Requirement: Meter settings and overlays

The settings file SHALL accept `meter.enabled`, a boolean (default `true`), and `meter.text`, a
non-empty string whose default is
`[meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed}`. The text SHALL accept the
placeholders `{steps}`, `{max}`, `{remaining}`, `{spend}` and `{elapsed}`; any other placeholder
SHALL be rejected at load with an error naming it and listing the accepted placeholders, and an
empty or whitespace-only text SHALL be rejected naming the key; both refusals collect with the
file's other problems and apply no settings. Both keys are user scope, and a project settings file
SHALL refuse them under its existing not-allowed rule. The meter's effective value SHALL be resolved
in ADR-0048's composition order: the shipped default, then a shipped class overlay, then a shipped
mode overlay, then the user's settings value; a layer that names a field replaces the earlier value
of that field, and a layer that names none leaves it unchanged. When the resolved `enabled` is
false no meter is composed for the model and no meter segment is shown in the TUI. The setting is
display and context only: it SHALL NOT change tokens, budgets, approvals or the cost limit, and it
SHALL NOT change the session format.

#### Scenario: Missing keys yield the shipped meter

- **GIVEN** a settings file without `meter`
- **WHEN** settings are resolved
- **THEN** the meter is enabled with the default text

#### Scenario: A class overlay switches the meter off

- **GIVEN** a shipped class overlay for `small` that sets `enabled` to false
- **WHEN** the meter resolves for a run of class `small`
- **THEN** the meter is off, while a run of another class keeps the default meter

#### Scenario: A mode overlay changes the text

- **GIVEN** a shipped mode overlay for `print` that sets a text
- **WHEN** the meter resolves for a print-mode run
- **THEN** the resolved text is the overlay's text, for the model's context and for the host's observer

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

#### Scenario: The project scope cannot carry the meter

- **GIVEN** a project settings file that names `meter`
- **WHEN** the project scope is validated
- **THEN** it is refused as a project settings key that is not allowed
