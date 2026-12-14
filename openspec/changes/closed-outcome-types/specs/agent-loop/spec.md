## ADDED Requirements

### Requirement: The harness tool-calling outcome is a closed set

`AgentToolCallingResult` SHALL be a C# 15 closed hierarchy. The harness's dispatch SHALL name every
outcome and SHALL NOT contain a wildcard arm that lets the call proceed. A call SHALL reach the
approval prompt only through an explicit `Proceed` outcome; an outcome the harness does not name
SHALL fail the build instead of falling through to running the call.

#### Scenario: Every outcome is handled by name

- **GIVEN** the `Proceed` and `Block` outcomes
- **WHEN** the harness maps a tool-calling result
- **THEN** each outcome has its own arm and no wildcard proceeds with the call

#### Scenario: A blocked call never reaches approval

- **GIVEN** a ToolCalling handler that blocks the call
- **WHEN** the harness maps the result
- **THEN** the call is denied with the reason and nothing is approved or executed
