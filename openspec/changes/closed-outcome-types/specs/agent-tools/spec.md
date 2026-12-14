## ADDED Requirements

### Requirement: The spill outcome is one exclusive case

A best-effort spill write SHALL produce exactly one outcome: `Spilled(path)`, `TooLarge` or
`Failed(error)`. The caller SHALL NOT be able to observe a spill pointer together with a failure or
with the too-large marker. A failure SHALL emit the failure notice and bound the result with the
count-only marker, and a too-large result SHALL emit no failure notice.

#### Scenario: A failed write reports the failure and no pointer

- **GIVEN** a spill directory that cannot be created
- **WHEN** a tool result over the limit is admitted
- **THEN** the failure notice is emitted once and the model receives the count-only marker

#### Scenario: A pointer and a failure never arrive together

- **GIVEN** any spill outcome
- **WHEN** a caller matches it
- **THEN** it carries a path, a too-large marker or an error, never two of them
