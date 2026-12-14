## ADDED Requirements

### Requirement: The Mermaid result and sequence statement sets are closed

The renderer's result SHALL be a closed set whose only variants are `MermaidDiagramResult` (the
drawing) and `MermaidFallbackResult` (the source and one reason). Its sequence statement set SHALL
be a closed set whose only cases are `SequenceMessage` and `SequenceNote`. A host's dispatch over
either set SHALL be exhaustive without a fallback arm, so a variant a host does not handle fails to
compile instead of drawing nothing or failing a cast.

#### Scenario: A result is the drawing or the reason

- **GIVEN** a source the renderer draws and a source it cannot draw
- **WHEN** each is rendered and matched against the closed result set
- **THEN** the first yields exactly a `MermaidDiagramResult`, the second exactly a
  `MermaidFallbackResult`, and no result is both or neither

#### Scenario: An unhandled sequence statement does not compile

- **GIVEN** the closed sequence statement set and a dispatch that matches every declared case
- **WHEN** a new statement case is added without an arm in the dispatch
- **THEN** the build fails with a non-exhaustive match error, so the new statement cannot silently
  draw only the lifeline
