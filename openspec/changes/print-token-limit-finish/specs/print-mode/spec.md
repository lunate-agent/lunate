## ADDED Requirements

### Requirement: A token-budget stop is a finished run

When a run's terminal event is `RunFinished` carrying the `token_limit` stop reason — the run
stopped because its configured token budget was exhausted before a model call — print mode SHALL
treat the run as finished, not as a run that never finished. It SHALL write the final answer (the
text of the last assistant message with content) to stdout exactly as it does for the other finish
reasons, SHALL write one diagnostic line to stderr naming the token limit, and SHALL exit 1, the
contract's exit code for a run that failed before a clean finish. The diagnostic SHALL NOT say that
the run ended without a finish event, because one arrived.

The "the run ended without a finish event" diagnostic SHALL be reserved for a stream that carried no
stop reason at all: a run whose terminal event was a `RunFinished` or `RunError` without a mapped
reason SHALL be diagnosed with the reason it carried, so a reason added to the vocabulary later can
never be reported as a missing terminal event.

#### Scenario: A token-budget stop names the limit and keeps the failure exit code

- **GIVEN** a print run whose token budget is exhausted before a model call, so its terminal event is
  `RunFinished` with `token_limit`
- **WHEN** print mode finishes
- **THEN** stderr carries one diagnostic naming the token limit, stdout carries the final answer,
  the exit code is 1, and no diagnostic says the run ended without a finish event

#### Scenario: A missing finish event keeps its own diagnostic

- **GIVEN** a print run whose stream ended without any stop reason
- **WHEN** print mode finishes
- **THEN** stderr carries "the run ended without a finish event." and the exit code is 1

#### Scenario: An unmapped reason is reported as itself

- **GIVEN** a print run whose terminal event carries a stop reason print mode does not map
- **WHEN** print mode finishes
- **THEN** the stderr diagnostic names that reason and never claims that no finish event arrived,
  and the exit code is 1
