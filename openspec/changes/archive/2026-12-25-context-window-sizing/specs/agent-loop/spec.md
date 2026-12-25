## ADDED Requirements

### Requirement: Shared context-window resolution

The harness SHALL resolve the run's model context window in one place, preferring the active
model's declared positive context window and otherwise the configured catalog entry for the run's
model id; a missing, unmapped or non-positive window SHALL be treated as unknown. Compaction,
tool-output spill sizing and the file-read window SHALL all use that one resolved window. When the
window is unknown, compaction SHALL keep its documented 128,000-token default and the spill
threshold and read window SHALL fall back to their 2,000 floor rather than a larger default.

#### Scenario: One window feeds compaction and both derived sizes

- **GIVEN** a run with a catalog entry declaring a 128,000-token window
- **WHEN** the run resolves its sizes and evaluates compaction
- **THEN** compaction uses the 128,000 window and the spill threshold and read window derive from
  the same value

#### Scenario: An unknown window keeps each consumer's honest fallback

- **GIVEN** a run whose model id is unmapped or has no context window
- **WHEN** compaction and the two sizes resolve
- **THEN** compaction uses its 128,000-token default while the spill threshold and read window stay
  at 2,000
