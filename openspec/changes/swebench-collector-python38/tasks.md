## 1. Tests first

- [x] 1.1 Add a test that parses the collector as Python 3.8 syntax, requires the deferred-annotation
      form it uses, and rejects a module-level PEP 585 subscript.
- [x] 1.2 Extend the fake Docker fixture to write `collector.log` and `collector-exit-code`, and add
      an adapter test that a nonzero collector is recorded as a collector failure with its traceback,
      not as an empty patch.
- [x] 1.3 Add a summary-row test that a `run.json` collector failure reaches the row's `failure` and
      `collectorTraceback` instead of `empty patch`.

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
- [ ] 4.2 Run the touched test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [ ] 4.3 Add the change line to `changes/<pull-request-number>.md` and archive the change as the
      last commit.
