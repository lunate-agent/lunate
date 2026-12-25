## ADDED Requirements

### Requirement: Small prompt class overlay

The shipped `small` class overlay SHALL carry two instructions in this order: locate first — find
the file that owns an answer in the repository's prose before answering; then verify before
finishing — before reporting a task done, re-read the changed file or run the narrow check that
demonstrates the change and say which evidence was used, and when no check is available say what
was not verified instead of asserting success. A profile whose prompt class is `standard` SHALL
compose neither instruction. The overlay SHALL be an embedded resource of the binary, so a build
cannot drop its text silently, and the composed `small` prompt SHALL stay within the 1,000-token
budget measured by the documented `chars / 4` estimator.

#### Scenario: Small prompt carries locate-first then verify-before-finishing

- **GIVEN** a profile selecting the `small` prompt class
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt contains the locate-first text before the verify-before-finishing
  text in that order

#### Scenario: Standard prompt carries neither instruction

- **GIVEN** a profile selecting the `standard` prompt class
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt contains neither the locate-first nor the verify-before-finishing
  text

#### Scenario: The small overlay ships in the embedded resources

- **GIVEN** the built Lunate.Coding assembly
- **WHEN** its embedded resources are read for the `small` class overlay
- **THEN** the resource exists and its text carries both the locate-first and verify-before-finishing
  instructions

#### Scenario: The composed small prompt stays within the token budget

- **GIVEN** an empty `AGENTS.md` chain and a profile selecting `small`
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt measures under 1,000 tokens by the documented `chars / 4` estimator
