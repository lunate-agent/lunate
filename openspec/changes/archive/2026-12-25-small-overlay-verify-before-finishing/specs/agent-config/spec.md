## MODIFIED Requirements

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
