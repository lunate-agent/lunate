## 1. Tests first

- [x] 1.1 Add a test that parses the collector as Python 3.8 syntax, requires the deferred-annotation
      form it uses, and rejects a module-level PEP 585 subscript.

- [x] 1.2 Extend the fake Docker fixture to write `collector.log` and `collector-exit-code`, and add
      an adapter test that a nonzero collector is recorded as a collector failure with its traceback,
      not as an empty patch.
- [x] 1.3 Add a summary-row test that a `run.json` collector failure reaches the row's `failure` and
      `collectorTraceback` instead of `empty patch`.
- [x] 1.4 Add a test that executes the collector with a Python 3.8 interpreter over a repository with
      an edit, a new file and a crash dump, and one that executes the pre-fix annotation form under the
      same interpreter and requires its `TypeError`, so the check proves its interpreter is 3.8.
- [x] 1.5 Fail, rather than skip, the execution test when `LUNATE_PYTHON38` names an interpreter that
      is not 3.8, so a CI leg that lost its interpreter cannot pass silently.

## 2. The collector and the container script

- [x] 2.1 Make the collector 3.8-safe with `from __future__ import annotations` and no module-level
      PEP 585 subscript.
- [x] 2.2 Make `run.sh` write the collector's log and exit code, keep them in `lunate.log`, and keep
      its own exit status Lunate's.
- [x] 2.3 Record `collectorExitCode`, `collectorTraceback` and `failure` in the adapter's instance row,
      mark the instance uncompleted, and keep `patch.diff` and the collector output as evidence.

## 3. Predictions and the committed summary

- [x] 3.1 Write an empty prediction for a row that has no trusted patch, so a failed collector never
      submits a partial diff to the official evaluation.
- [x] 3.2 Carry the collector failure and traceback into `read_lunate_row`, ahead of the derived
      `empty patch`, and report the reason in the adapter's failed-instance line.

## 4. Docs and gates

- [x] 4.1 Document the collector artifacts and the distinct failure in `eval/README.md`.
- [x] 4.2 Run the touched test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [x] 4.3 Install Python 3.8 in the CI `platform` job after its platform checks and run the collector's
      test against it with `LUNATE_PYTHON38`, so the gate executes the collector on the images' Python.
- [x] 4.4 Add the change line to `changes/<pull-request-number>.md` and archive the change as the
      last commit.
