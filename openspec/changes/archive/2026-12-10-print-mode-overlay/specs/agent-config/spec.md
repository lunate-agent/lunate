## ADDED Requirements

### Requirement: Print overlay selection setting

`printOverlay` SHALL be a boolean key, default `false`, and it SHALL be the explicit, by-name
selection of the `print` mode overlay (#1110 decision 1). Unset — the default — a print (`-p`)
composition SHALL be the base prompt byte for byte; `true` SHALL compose the embedded `print` section
after the base prompt. The key SHALL change prompt text only and SHALL NOT change the tool set a print
run withholds, which is the mode's own. A non-boolean value SHALL be refused at load, naming
`printOverlay` and that it must be `true` or `false`, and applying no settings. The key SHALL have no
environment-variable override. It SHALL be accepted in both scopes — the user settings file and a
project settings file (`user, project`) — because the card lets a user *or a project* select the
layer by name: a `-p` run SHALL resolve the row from user settings and from the workspace's project
settings, and either row SHALL turn the layer on. The selection SHALL be additive and SHALL never be
narrowed by a project: a project row turns the layer on and SHALL NOT turn a user's selection off.
The key SHALL appear in the generated settings reference like every other accepted key.

#### Scenario: The overlay is off by default

- **GIVEN** a settings file without `printOverlay`
- **WHEN** settings resolve
- **THEN** the print overlay is off and a print composition is the base prompt byte for byte

#### Scenario: The setting turns the layer on

- **GIVEN** `printOverlay` set to `true`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the print overlay is on and the `print` section follows the base prompt

#### Scenario: A non-boolean setting is refused by its key

- **GIVEN** `printOverlay` set to the string `"yes"`
- **WHEN** settings resolve
- **THEN** loading is refused naming `printOverlay` and that it must be `true` or `false`, and no
  settings are applied

#### Scenario: A project settings file selects the layer

- **GIVEN** a user settings file without `printOverlay` and a project settings file setting it to
  `true`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the project row turns the layer on and the `print` section follows the base prompt

#### Scenario: A non-boolean project setting is refused by its key

- **GIVEN** a project settings file setting `printOverlay` to the string `"yes"`
- **WHEN** a print run resolves its settings
- **THEN** the run is refused naming `printOverlay` and that it must be `true` or `false`, and no
  settings are applied

#### Scenario: A project row never turns the user's selection off

- **GIVEN** a user settings file with `printOverlay` set to `true` and a project settings file
  setting it to `false`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the overlay is on and the `print` section follows the base prompt
