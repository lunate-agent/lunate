## REMOVED Requirements

### Requirement: The patch collector runs on the image's Python 3.8

**Reason**: 3.8 is not the oldest interpreter an official image ships. The images for some instance ids
ship Python 3.6, where the `from __future__ import annotations` form this requirement mandates is a
`SyntaxError` on the collector's first line, so every affected instance loses the patch the model wrote
(#1105). The executed check this requirement pins stays, on the Python 3.8 the CI gate installs.

**Migration**: The replacement requirement keeps the collector's artifacts and the executed 3.8 check
and lowers the floor to 3.6: the annotation is quoted instead of deferred, and a `subprocess` keyword
3.6 rejects is not used.

## ADDED Requirements

### Requirement: The patch collector runs on the image's Python 3.6

The patch collector the adapter writes into an instance SHALL run on Python 3.6, the oldest interpreter
the official SWE-bench instance images ship. It SHALL NOT use `from __future__ import annotations`. Every
annotation it defines SHALL be a string or use only `typing` names, so Python 3.6 never evaluates a PEP
585 subscript or a PEP 604 union when a function is defined, and the collector SHALL NOT evaluate either
form at module level either. It SHALL NOT pass a `subprocess` keyword that Python 3.6 does not accept,
because such a call raises `TypeError` before the collector reads the testbed.

A test SHALL parse the collector as Python 3.6 syntax and SHALL enforce each of those forms, so a later
convenience import, annotation or `subprocess` keyword fails the test before a fifty-instance run. That
test needs no 3.6 interpreter, so it runs wherever the suite runs. A test SHALL also execute the
collector with the oldest interpreter the host offers over a repository holding an edit, a new file and
a crash dump, and the CI gate SHALL install a Python 3.8 -- the oldest interpreter a standalone build
exists for -- and run the check with it, so the collector is proven by execution rather than by its
source shape alone. A host that does have a Python 3.6 SHALL execute the collector there instead, and
SHALL fail rather than skip when the variable naming it holds another version.

#### Scenario: A 3.6 image defines the collector's functions

- **GIVEN** the collector source the adapter writes into an instance
- **WHEN** it is parsed as Python 3.6 syntax and its annotation and `subprocess` forms are checked
- **THEN** the source parses, every annotation is a string or a `typing` form, no PEP 585 or PEP 604
  expression is evaluated, and every `subprocess` keyword is one 3.6 accepts

#### Scenario: The 3.7 future import fails the check

- **GIVEN** a collector source that defers its annotations with `from __future__ import annotations`
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the future import, so the defect is caught before a run

#### Scenario: An evaluated PEP 585 subscript or PEP 604 union fails the check

- **GIVEN** a collector source that evaluates a PEP 585 subscript or a PEP 604 union, in an annotation
  or at module level
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the expression, so the defect is caught before a run

#### Scenario: A 3.7-only subprocess keyword fails the check

- **GIVEN** a collector source that calls `subprocess.run(capture_output=True)`
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the keyword, so a collector that would raise `TypeError` on 3.6 is
  caught before a run

#### Scenario: The oldest interpreter on the host collects a patch

- **GIVEN** the oldest Python interpreter the host offers and a repository with a tracked edit, an
  untracked new file and a crash core dump
- **WHEN** the collector source the adapter writes into an instance is executed with that interpreter
- **THEN** it exits 0 with no traceback and writes a patch holding the edit and the new file and nothing
  from the crash dump

#### Scenario: The executing check proves its interpreter is old

- **GIVEN** the collector's pre-#1091 form, whose `subprocess.CompletedProcess[bytes]` annotation is
  evaluated at definition time
- **WHEN** it is executed with the same interpreter
- **THEN** it exits nonzero with `TypeError: 'type' object is not subscriptable`, so a newer interpreter
  could not pass the check in its place

#### Scenario: A 3.6 interpreter rejects the pre-fix future import

- **GIVEN** a Python 3.6 interpreter and the collector's pre-#1105 form, which imports `annotations` from
  `__future__`
- **WHEN** it is executed with that interpreter
- **THEN** it exits nonzero with `SyntaxError: future feature annotations is not defined`, so the floor
  is proven by execution wherever a 3.6 interpreter exists
