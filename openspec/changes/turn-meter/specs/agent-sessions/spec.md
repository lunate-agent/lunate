# Spec delta — turn-meter

## ADDED Requirements

### Requirement: Meter layer record

A run SHALL record the meter layers that composed it: each contributing layer by name and in
composition order, whether it was shipped (defaulted) or chosen by the person, the project or an
overlay, and both layers' final on/off — the model-context layer and the TUI layer. A shipped default
that contributes SHALL be recorded as a defaulted layer: an interactive run's TUI layer is on by
default, so an interactive run that configured nothing SHALL record that defaulted footer layer and
both final states. An explicitly selected footer state SHALL itself be a recorded layer, so a run
whose model layer is unconfigured and whose `meter.footer` is set records that layer and both final
states. The record SHALL ride the existing prompt-section entry under the section name
`meter-layers`, so the session format gains no entry type and needs no version bump. The record
SHALL NOT contain the meter's rendered text or its per-turn numbers: the meter is display and
context, not history, and a resume recomposes the layers from the current binary and records the
layers it now runs with rather than replaying a stored meter.

A run in which no layer contributed SHALL record nothing: a print run with no meter setting has no
footer to show and its model layer stays off, so its session's entries stay as they were. A resume
or model change SHALL append the record for the layers it now resolves. A session SHALL print its
latest meter layer record without a model call.

#### Scenario: A run with the model meter on records its layers

- **GIVEN** a session whose settings select the model-context meter and add a matching overlay row
- **WHEN** the harness is composed and the session is read back
- **THEN** one `meter-layers` prompt-section entry names the plain setting and the row in
  composition order, marks each as chosen, says the model layer is on, and states the footer
  layer's final on/off

#### Scenario: A footer-only configuration records both layers

- **GIVEN** a session whose settings set `meter.footer` false and leave the model layer unconfigured
- **WHEN** the harness is composed and the session is read back
- **THEN** one `meter-layers` entry names the footer layer as chosen, says the model layer is off,
  and says the footer layer is off

#### Scenario: The record carries no meter text

- **GIVEN** a session whose model meter is on
- **WHEN** the session file is read back
- **THEN** the `meter-layers` entry holds no rendered meter text or turn numbers, and no message
  entry carries the meter

#### Scenario: An unconfigured interactive run records its defaulted footer

- **GIVEN** a session whose settings do not mention the meter
- **WHEN** an interactive harness is composed and the session is read back
- **THEN** one `meter-layers` entry names `meter.footer` as defaulted, says the model layer is off,
  and says the footer layer is on

#### Scenario: An unconfigured print run records nothing

- **GIVEN** a session whose settings do not mention the meter
- **WHEN** a print harness is composed
- **THEN** no `meter-layers` entry is written, because print mode has no footer to show and its
  model layer stays off

#### Scenario: The session prints its layers without a model call

- **GIVEN** a session with a recorded `meter-layers` entry
- **WHEN** the person runs `/session`
- **THEN** the report shows the layer record, and the model's request count is unchanged
