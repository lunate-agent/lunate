## ADDED Requirements

### Requirement: The patch collector runs on the image's Python 3.8

The patch collector the adapter writes into an instance SHALL run on Python 3.8, the oldest interpreter
the official SWE-bench images ship. Its annotations SHALL be deferred with
`from __future__ import annotations` or use only 3.8-safe typing, and it SHALL NOT evaluate a PEP 585
subscript at module level. A test SHALL parse the collector as Python 3.8 syntax and SHALL enforce the
deferred-annotation form it uses, so a later annotation that 3.8 cannot evaluate fails the test before a
fifty-instance run.

#### Scenario: A 3.8 image defines the collector's functions

- **GIVEN** the collector source the adapter writes into an instance
- **WHEN** it is parsed as Python 3.8 syntax and its annotation form is checked
- **THEN** the source parses, and every function annotation is deferred or 3.8-safe rather than
  evaluated at definition time

#### Scenario: A module-level PEP 585 subscript fails the check

- **GIVEN** a collector source with a PEP 585 subscript that is evaluated at module level and no
  deferred annotations
- **WHEN** the collector's Python 3.8 check runs
- **THEN** the check fails, naming the module-level subscript, so the defect is caught before a run

### Requirement: A collector failure is not an empty patch

When the patch collector exits nonzero, the adapter SHALL record that failure as itself: the
collector's exit code, a failure reason distinct from `empty patch`, and the collector's traceback on
the instance row. The container script SHALL write the collector's exit code and output beside the
patch instead of discarding them. The adapter SHALL NOT mark the instance completed, SHALL NOT submit
a partial or stale patch as a prediction, and SHALL keep the collector output and `patch.diff` as
evidence. The committed summary row SHALL carry the collector's failure reason and traceback, not
`empty patch`.

#### Scenario: A raising collector is recorded as a collector failure

- **GIVEN** a container run whose collector writes a traceback and exits 1
- **WHEN** the adapter finishes the instance
- **THEN** the instance row records the collector exit code, a collector failure reason and the
  traceback, the instance is not completed, and the failure is not `empty patch`

#### Scenario: A failed collector submits no patch

- **GIVEN** a container run whose collector exits nonzero after leaving a partial `patch.diff`
- **WHEN** the adapter writes the prediction
- **THEN** the prediction's `model_patch` is empty, no official evaluation is requested for that
  instance, and the partial diff and collector traceback remain on disk as evidence

#### Scenario: The committed summary names the harness failure

- **GIVEN** an instance whose `run.json` row carries a collector failure
- **WHEN** the orchestrator writes the committed summary row
- **THEN** the row's `failure` names the collector failure and carries its traceback, rather than
  reporting `empty patch`

#### Scenario: A successful collector still produces the patch

- **GIVEN** a container run whose collector exits 0 and writes a diff
- **WHEN** the adapter finishes the instance
- **THEN** `patch.diff` is the prediction's `model_patch`, the row is completed when Lunate exited 0,
  and no collector failure is recorded
