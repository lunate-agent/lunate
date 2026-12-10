## ADDED Requirements

### Requirement: Prompt-layer record

A print (`-p`) run SHALL record the prompt layers it composed on its session as one prompt-section entry named `layers`: the layer names in composition order, one per line, the base first (`base`) and the mode overlay after it (`print`) when the `printOverlay` settings row selected it. The entry SHALL ride the existing prompt-section entry, so the session format and its schema stay unchanged, and it SHALL be a record rather than instruction: a resumed run SHALL recompose from the current binary and record the selection it now runs with — appending a new entry when that selection changed and appending none when it did not — instead of replaying the recorded names. A replacement `--system-prompt` directive SHALL own the whole prompt, so no layer composes and the run SHALL record no `layers` entry (its existing `system` entry names the replacement); a `--append-system-prompt` directive SHALL leave the layer record unchanged. A run with no session (`--no-session`) SHALL write no record. An interactive or ACP run composes the base alone and its session entries stay as they are.

#### Scenario: A print run with the row off records the base

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the run composes its prompt on a session
- **THEN** the session carries one `layers` prompt-section entry whose text is `base`

#### Scenario: A print run with the row on records the base and the layer

- **GIVEN** a print run with `printOverlay` on
- **WHEN** the run composes its prompt on a session
- **THEN** the session's `layers` entry carries `base` on its first line and `print` on the second, in composition order

#### Scenario: A resume records the selection it now runs with

- **GIVEN** a session started by a print run with the row off
- **WHEN** it is resumed with the row on
- **THEN** the resume appends a `layers` entry naming `base` and `print`, and a further run with the same selection appends no second entry

#### Scenario: A replacement directive leaves no layer record

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the run creates its session
- **THEN** the session carries the `system` entry with `<text>` and no `layers` entry

#### Scenario: No session writes no layer record

- **GIVEN** a print run with `--no-session`
- **WHEN** the run composes its prompt
- **THEN** no session file and therefore no layer record is written
