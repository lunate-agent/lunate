## MODIFIED Requirements

### Requirement: The decide tool is information only

The chat model SHALL be able to call a `decide` tool that hands the primitive a state and one or more
named questions and returns the per-question results, batched in a single call. The tool SHALL be
offered only when a `decision` usage profile is configured and the mode offers it; print mode offers
exactly `read`, `write`, `edit` and `bash`, so a `-p` run SHALL NOT declare `decide` even when a
profile resolves and `decisions.tool` is on. Its cost SHALL appear under the `decision` usage in
`/cost`, and its result SHALL be information for the model — never an approval, never an answer to a
question the user was asked, and never a substitute for the approval prompt.

#### Scenario: One call returns several answers

- **GIVEN** a configured `decide` tool and a call with a state and three questions
- **WHEN** the tool returns
- **THEN** the model receives three keyed results, each with its answer, probability and distribution

#### Scenario: A decision taken through the tool approves nothing

- **GIVEN** a model that calls `decide` and receives an `approve` answer for a state describing a tool
  call
- **WHEN** the model then calls that tool
- **THEN** the ordinary approval path runs exactly as it would have without the decision, and no
  approval is granted or skipped

#### Scenario: The tool is absent without a decision profile

- **GIVEN** a session with no `decision` usage profile configured
- **WHEN** the tool list is assembled
- **THEN** the `decide` tool is not offered

#### Scenario: A print run does not offer the decide tool

- **GIVEN** a print run with a resolved `decision` usage profile and `decisions.tool: on`
- **WHEN** the first model request is composed
- **THEN** the declared tools are exactly `read`, `write`, `edit` and `bash`, and `decide` is absent
