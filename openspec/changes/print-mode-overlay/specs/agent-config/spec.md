## ADDED Requirements

### Requirement: Print overlay selection setting

`printOverlay` SHALL be a boolean key in the user settings file, default `false`, and it SHALL be the
explicit, by-name selection of the `print` mode overlay (#1110 decision 1). Unset — the default — a
print (`-p`) composition SHALL be the base prompt byte for byte; `true` SHALL compose the embedded
`print` section after the base prompt. The key SHALL change prompt text only and SHALL NOT change the
tool set a print run withholds, which is the mode's own. A non-boolean value SHALL be refused at
load, naming `printOverlay` and that it must be `true` or `false`, and applying no settings. The key
SHALL have no environment-variable override. It SHALL be user scope only, so a project settings file
carrying it is refused like every other key a project may not hold: a `-p` run resolves user settings
only, and a repository SHALL NOT select the prompt layer its users' runs compose. The key SHALL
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

#### Scenario: A project settings file cannot select the layer

- **GIVEN** a project settings file carrying `printOverlay`
- **WHEN** settings resolve with that project file
- **THEN** the project file is refused and the user's overlay selection is unchanged
