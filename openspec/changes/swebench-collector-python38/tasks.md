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

## 5. Rework: the 3.8 install on the current runner image (#1091)

- [x] 5.1 Install the 3.8 the leg executes with from the pinned standalone CPython 3.8 build, downloaded
      and checksum-verified in the step, instead of `actions/setup-python`: that action publishes no 3.8
      build for a newer Ubuntu runner image, so the install itself failed the `platform` job before the
      check ran.
- [x] 5.2 Re-run the preflight suite against a real CPython 3.8.20 with `LUNATE_PYTHON38` set (22 tests
      pass), including the two that execute the collector and its pre-fix form; the downloaded Linux
      build cannot execute on the worker's macOS host, so the leg's own evidence is the CI run's.
- [x] 5.3 Merge `origin/main` (never rebase), re-archive the change as the last commit, and keep the
      change's design decision on the gate's interpreter in step with the step it now runs.
