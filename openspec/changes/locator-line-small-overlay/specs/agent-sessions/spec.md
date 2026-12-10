## ADDED Requirements

### Requirement: The prompt class a session ran with

A session that composes a system prompt SHALL record the prompt class it composed with, so a reader
can tell from the session file which shipped layer a run carried, and why. The record SHALL ride the
existing prompt-section entry — a `prompt-class` section whose text carries the resolved class and
whether the selected profile chose it or an absent value defaulted it as `chosen`/`defaulted` — so
the session format and its schema do not change and a file written by an older binary still loads.
A class the profile names SHALL be recorded as chosen even when that class ships no overlay, because
the record says what the run selected; an absent value SHALL be recorded as defaulted, so the
fallback is visible rather than silent. The record SHALL be written by every composition path (print,
interactive and ACP) on the session it composes for, and SHALL NOT be written fileless. The record
SHALL NOT be replayed as instruction: a resume recomposes from the current binary and records the
class it now runs with, unlike the `system` and `system-append` directive sections, which replay. A
composition whose prompt is replaced by `--system-prompt` carries no class layer and SHALL record
none. A recomposition that resolves the same record SHALL NOT append a duplicate entry; one that
resolves a different class SHALL append the new record.

#### Scenario: A chosen class is recorded

- **GIVEN** a profile with `promptClass` set to `small` and a fresh session
- **WHEN** the system prompt is composed for that profile
- **THEN** the session carries one `prompt-class` prompt-section entry reading `small (chosen)`

#### Scenario: The default class is recorded as defaulted

- **GIVEN** a profile without `promptClass` and a fresh session
- **WHEN** the system prompt is composed for it
- **THEN** the session carries a `prompt-class` prompt-section entry reading `standard (defaulted)`

#### Scenario: A replaced prompt records no class

- **GIVEN** a launch that replaces the system prompt through `--system-prompt`
- **WHEN** the run composes and records its prompt
- **THEN** the session carries no `prompt-class` entry, because no class layer composed

#### Scenario: A recomposition with the same class adds no duplicate

- **GIVEN** a session whose composition already recorded its class
- **WHEN** a further composition resolves the same record
- **THEN** the session still carries exactly one `prompt-class` entry

#### Scenario: A model switch that changes the class records the new one

- **GIVEN** a session recorded with one prompt class
- **WHEN** a model switch composes with a profile whose class differs
- **THEN** the session appends a `prompt-class` entry for the newly composed class, after the old one

#### Scenario: The record is not instruction

- **GIVEN** a resumed session whose last `prompt-class` entry names `small`
- **WHEN** the session resumes with a profile that defaults to `standard`
- **THEN** the composed prompt carries no small overlay and the session records `standard (defaulted)`

#### Scenario: Each composition path records it

- **GIVEN** a print run, an interactive session and an ACP session with a selected class
- **WHEN** each composes its system prompt
- **THEN** each one's session file carries the `prompt-class` entry for the class it composed with
