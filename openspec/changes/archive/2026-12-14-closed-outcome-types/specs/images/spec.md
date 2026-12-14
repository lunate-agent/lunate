## ADDED Requirements

### Requirement: The clipboard outcome is one exclusive case

The clipboard probe SHALL report exactly one outcome: `Image(data, helper)`, `Empty(helper)`,
`Unavailable(helper)`, `TooLarge(length, helper)` or `TimedOut(helper)`, each carrying only the
fields its outcome uses. The resolver SHALL name every outcome; an outcome that is not `Image` SHALL
be refused before any format, size or dimension check and SHALL never attach data.

#### Scenario: A non-image outcome is refused, not attached

- **GIVEN** a clipboard helper that times out
- **WHEN** `@clipboard` is submitted
- **THEN** the submission is refused with a timeout message and no image is attached

#### Scenario: Only the image outcome carries bytes

- **GIVEN** any clipboard outcome
- **WHEN** it is inspected
- **THEN** only the `Image` case exposes image data, and every other case exposes only its own fields
