## ADDED Requirements

### Requirement: The prompt layers a session ran with

A session SHALL record every prompt layer whose text contributed to its composed system prompt, by
name, in composition order, and with how it was resolved — chosen by the selected profile or named
by a default. The record SHALL ride the existing prompt-section entry, so the session format and its
schema do not change and a file written by an older binary still loads: today the class overlay is
the only layer, so its entry is a `prompt-class` section whose text carries the resolved class and
`chosen` or `defaulted`. A class that ships no overlay contributes no text, so it records nothing and
the session of an unset, `standard` or unknown class is exactly what it was; the record appears when
a class layer composes. The record SHALL be written by every composition path (print, interactive and
ACP) on the session that composition belongs to, and SHALL be written for no other session. It SHALL
be distinct from a mode layer's `layers` entry: a session may carry both, a class entry is written on
every path when a class layer contributes, and a mode entry is written only where a mode layer
composes. The record SHALL NOT be replayed as instruction: a resume recomposes from the current
binary and records
the layers it now runs with, unlike the `system` and `system-append` directive sections, which
replay. A composition whose prompt is replaced by `--system-prompt` carries no layer and SHALL record
none. A recomposition that resolves the same record SHALL NOT append a duplicate entry; one that
resolves a different record SHALL append the new one after the old.

#### Scenario: A selected class layer is recorded

- **GIVEN** a profile with `promptClass` set to `small` and a fresh session
- **WHEN** the system prompt is composed for that profile
- **THEN** the session carries one `prompt-class` prompt-section entry reading `small (chosen)`, and
  the composition carries the small overlay

#### Scenario: A defaulted class layer says so

- **GIVEN** a resolved class of `small` that no profile named, such as a family default
- **WHEN** the system prompt is composed for it
- **THEN** the session's `prompt-class` entry reads `small (defaulted)`

#### Scenario: A class that ships no overlay records nothing

- **GIVEN** a profile without `promptClass`, or one naming `frontier`
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt is the base prompt and the session carries no `prompt-class` entry

#### Scenario: A replaced prompt records no class

- **GIVEN** a launch that replaces the system prompt through `--system-prompt`
- **WHEN** the run composes and records its prompt
- **THEN** the session carries no `prompt-class` entry, because no class layer composed

#### Scenario: A recomposition with the same layer adds no duplicate

- **GIVEN** a session whose composition already recorded its class layer
- **WHEN** a further composition resolves the same record
- **THEN** the session still carries exactly one `prompt-class` entry

#### Scenario: The record is not instruction

- **GIVEN** a resumed session whose last `prompt-class` entry names `small`
- **WHEN** the session resumes with a profile that resolves to `standard`
- **THEN** the composed prompt carries no small overlay and records no class layer, because none
  composed

#### Scenario: The class record does not replace a mode record

- **GIVEN** a session that already carries a `layers` prompt-section entry
- **WHEN** the class layer for a profile selecting `small` composes on it
- **THEN** the session carries the existing `layers` entry unchanged and a separate `prompt-class`
  entry reading `small (chosen)`

#### Scenario: Each composition path records it

- **GIVEN** a print run, an interactive session and an ACP session with a profile selecting `small`
- **WHEN** each composes its system prompt
- **THEN** each one's session file carries the `prompt-class` entry reading `small (chosen)`
