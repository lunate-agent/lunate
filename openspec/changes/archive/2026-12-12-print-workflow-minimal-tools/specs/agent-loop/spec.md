## MODIFIED Requirements

### Requirement: Mode overlays

On top of the base prompt and the class overlay the selected profile's class composes, the composer
SHALL append at most one **mode overlay**, and only for a print (`-p`) run whose `printOverlay`
settings row is on (the row is `agent-config`'s, and it is user-settings only — a project settings
file cannot select the layer, so a cloned repository cannot change the prompt the run composes): the
embedded `print` overlay section then composes after the base and the class overlay, with the
`AGENTS.md` chain and the notes already substituted, as ADR-0048's fixed order puts the mode layer
last. The layer SHALL merge disabled: with the row unset a print run SHALL compose no mode overlay —
the bytes the composition carried before the layer existed, plus the class overlay when the selected
profile's class ships one, byte for byte — and an interactive run and an ACP run SHALL compose no
mode overlay whether or not the row is on, because the section exists only for the mode with nobody
in it; a class overlay is not a mode overlay and composes on every path, as `System prompt and
project instructions` says. The overlay SHALL be an embedded resource of the binary, so a release
changes it and nothing is fetched at runtime. The section SHALL state that the run is unattended, the
workflow the model follows there — reproduce the problem first, fix it, verify it with the test that
reproduced it, and stop when it is verified — and where the run stops. The 1,000-token budget SHALL
cover Lunate's own text — the base plus every layer composed onto it — and not the `AGENTS.md` chain
or the project notes. The launch directives SHALL keep their rule over the composed prompt: a
replacement `--system-prompt` is the whole prompt and replaces the overlay with it, and an
`--append-system-prompt` still appends last. A layer SHALL change only text, the mode's model-facing
tool set and limits — the tool set may be narrowed and never widened (which tools a print run
withholds is `print-mode`'s) — and SHALL NOT change the approval tier, the tool contract, the
provider, the session format or the usage accounting (ADR-0048 decision 2).

#### Scenario: The print overlay is off by default

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the prompt is composed
- **THEN** it is the composition with no mode overlay section — the base prompt, plus the class
  overlay when the selected profile's class ships one — byte for byte

#### Scenario: The print overlay composes last

- **GIVEN** a print run with `printOverlay` on in a repository whose `AGENTS.md` carries a rule
- **WHEN** the prompt is composed
- **THEN** the prompt is the base with the `AGENTS.md` block substituted, followed by the `print`
  overlay section, which states that the run is unattended, the four workflow steps and where the
  model stops

#### Scenario: The mode layer follows the class layer

- **GIVEN** a print run with `printOverlay` on and a profile naming `small`
- **WHEN** the prompt is composed
- **THEN** the prompt is the base prompt, then the small class overlay, then the `print` overlay
  section, in that order

#### Scenario: A project settings row cannot turn the mode layer on

- **GIVEN** a print run whose user settings file carries no `printOverlay` row and whose project
  settings file sets it to `true`
- **WHEN** the prompt is composed
- **THEN** it is the base composition with no mode overlay section, byte for byte, and the run
  reported the ignored project row as a warning

#### Scenario: Interactive and ACP compose the base unchanged

- **GIVEN** an interactive run and an ACP run with the same workspace, tool names, shell and date,
  with the `printOverlay` row on or off
- **WHEN** each composes its prompt
- **THEN** both carry no mode overlay section: each is the base composition, plus the class overlay
  when its selected profile's class ships one, and that text is unchanged from before this rule

#### Scenario: The budget covers every layer

- **GIVEN** an empty `AGENTS.md` chain and a print run with `printOverlay` on
- **WHEN** the prompt is composed
- **THEN** the base plus the `print` overlay measures under 1,000 tokens by the documented estimator

#### Scenario: A replacement directive replaces the overlay too

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the prompt is composed
- **THEN** the composed prompt is exactly `<text>` and carries no mode overlay section
