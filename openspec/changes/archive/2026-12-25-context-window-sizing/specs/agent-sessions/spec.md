## ADDED Requirements

### Requirement: Run size record

A run with a named model attached to a session SHALL record the resolved model context window,
spill threshold and read window on the session as a prompt-section entry under the section name
`run-sizes`, so the session format gains no entry kind and needs no schema bump. The record SHALL state all three
resolved values, marking the context window unknown when the model's window could not be resolved;
an explicitly overridden value SHALL be recorded as resolved. A run whose resolved record matches
the last `run-sizes` record SHALL NOT append a duplicate. `/session` SHALL print the latest
`run-sizes` record without a model call.

#### Scenario: A run records its resolved sizes

- **GIVEN** a session run with a named model whose catalog context window is 128,000
- **WHEN** the run starts
- **THEN** the session file carries a `run-sizes` prompt-section entry naming the 128,000 window,
  the resolved spill threshold and the resolved read window

#### Scenario: Overridden sizes are recorded as resolved

- **GIVEN** a named-model session run whose settings override the spill threshold and read window
- **WHEN** the run starts
- **THEN** the `run-sizes` record carries the overridden values, not the derived ones

#### Scenario: An unknown window records the fallback

- **GIVEN** a named-model session run whose model has no resolvable context window
- **WHEN** the run starts
- **THEN** the `run-sizes` record marks the window unknown and states the 2,000 token and line
  fallbacks

#### Scenario: A recomposition with the same sizes adds no duplicate

- **GIVEN** a session whose latest `run-sizes` entry holds the run's resolved sizes
- **WHEN** another run resolves the same record
- **THEN** the session still carries exactly one matching latest `run-sizes` entry

#### Scenario: The session summary prints the sizes without a model call

- **GIVEN** a session with a recorded `run-sizes` entry
- **WHEN** the person runs `/session`
- **THEN** the report shows the recorded context window, spill threshold and read window, and the
  model's request count is unchanged
