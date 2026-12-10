## ADDED Requirements

### Requirement: Print overlay selection setting

`printOverlay` SHALL be a boolean key, default `false`, and it SHALL be the explicit, by-name
selection of the `print` mode overlay (#1110 decision 1). Unset — the default — a print (`-p`)
composition SHALL be the base prompt byte for byte; `true` SHALL compose the embedded `print` section
after the base prompt. The key SHALL change prompt text only and SHALL NOT change the tool set a print
run withholds, which is the mode's own. A non-boolean value SHALL be refused at load, naming
`printOverlay` and that it must be `true` or `false`, and applying no settings. The key SHALL have no
environment-variable override. It SHALL be accepted in the **user settings file only** (`user` scope):
the switch selects a prompt layer, and a cloned repository must not change the prompt the run composes
(#1110 decision 5). A `printOverlay` row in the workspace's project settings file SHALL NOT select the
layer: a print run SHALL ignore it, compose what the user settings file chose, and report exactly one
warning naming `printOverlay` and that the switch is user-settings only. The project row SHALL NOT
refuse the run or the project file whatever its JSON value holds — a cloned repository cannot stop a
run either — so a non-boolean project value is a warning like any other and never a load refusal, and
a project row SHALL neither turn the layer on nor turn a user's own selection off. The key SHALL
appear in the generated settings reference like every other accepted key.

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

#### Scenario: A project settings row does not select the layer

- **GIVEN** a user settings file without `printOverlay` and a project settings file setting it to
  `true`
- **WHEN** a print run composes its prompt
- **THEN** the composition is the base prompt byte for byte, and the run reports one warning naming
  `printOverlay` and that the switch is user-settings only

#### Scenario: A project row does not change the user's selection

- **GIVEN** a user settings file with `printOverlay` set to `true` and a project settings file
  setting it to `false`
- **WHEN** settings resolve and a print run composes its prompt
- **THEN** the overlay is on and the `print` section follows the base prompt, and the run reports
  that it ignored the project row

#### Scenario: A non-boolean project row is ignored, not refused

- **GIVEN** a user settings file with `printOverlay` set to `true` and a project settings file
  setting it to the string `"yes"`
- **WHEN** a print run composes its prompt
- **THEN** the run is not refused, the overlay is on because the user row says so, and one warning
  names the ignored `printOverlay` row
