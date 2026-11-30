## 1. The paired comparison in `scripts/perf.sh`

- [x] 1.1 Add the test first in `tests/scripts/test_perf_comparison.py`: a head over the margin fails, a head within the margin passes, an absolute-budget miss alone passes, the notice/summary carries both measurements and the margin, the order and the quietest-of-two reading are pinned, and an unreadable or unstartable reference fails closed — with the hyperfine shim and two stub binaries.
- [x] 1.2 Add the reference path to `scripts/perf.sh`: `PERF_REFERENCE` (or a second positional argument), `PERF_MARGIN_PCT` defaulting to 25, the release → head → head → release passes, the floor/median per binary, and the exact integer comparison.
- [x] 1.3 Report on the comparison path: one notice annotation and one job-summary line on every run with both floors, both medians, the ratio, the margin and the absolute budget; the failure annotation names both floors, both medians and the margin.
- [x] 1.4 Fail closed when the reference cannot be run or its measurement cannot be read, naming what could not be read — never fall back to the absolute budget.

## 2. The CI job

- [x] 2.1 Fetch the newest published release in the `perf` job: `scripts/published_release.py` with tags in the checkout, then `install.sh --version <release> --prefix artifacts/release` (checksum-verified), passing the version to the report.
- [x] 2.2 Pass the release binary and `PERF_MARGIN_PCT` to `perf.sh`, and rewrite the job's prose so the measured method is stated (not the job's prose alone).

## 3. The gate self-tests

- [x] 3.1 In `scripts/gate-tests.sh`, pin the comparison with shims: a head over the margin fails, one within it passes, and an absolute-budget-only miss passes — so a comparison that stops detecting a regression is red.

## 4. Documentation and the durable record

- [x] 4.1 Rewrite `CONTRIBUTING.md`'s perf triage section to the new signal and document the method and the 25 % starting margin where the gate is documented.
- [x] 4.2 Add the `changes/<pull request>.md` changelog line.

## 5. Verify and archive

- [x] 5.1 Run the touched tests (`tests/scripts/test_perf_comparison.py`, `tests/scripts/test_perf_workflow.py`, `tests/scripts/test_perf_report.py`, the `gate-tests.sh` comparison checks) and the docs profile of the gate.
- [x] 5.2 `openspec validate relative-startup-perf-gate --type change --strict`, then `openspec validate --all --strict`.
- [x] 5.3 Sync the delta specs and archive the change as the last commit.
