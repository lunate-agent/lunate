# Tasks

## 1. Signal-kill classification in the infra module (test first)

- [x] 1.1 Add tests in `tests/scripts/test_swebench_infra.py` for a `128 + signal` exit with no
      `exit-code` file and no patch (137/SIGKILL and another signal), an exit-code file present
      (including a failing/signal-shaped code), a patch present, and a non-signal exit.
- [x] 1.2 Implement `signal_failure` in `scripts/eval/swebench_infra.py` naming the signal number
      and name, with failure text that names the signal; add a killed-row trajectory fixture under
      `tests/fixtures/swebench/infra/`.

## 2. Adapter and orchestrator evidence

- [x] 2.1 Extend `tests/scripts/swebench_adapter_support.py` to omit `exit-code` and patch files,
      and add adapter tests in `tests/scripts/test_swebench_adapter.py` proving a signal-killed
      run records kind `killed` with the signal, and an exit-code file present is not
      infrastructure.
- [x] 2.2 Apply the classifier in `scripts/eval/swebench_execution.py`, record `hasExitCodeFile`
      in the instance record, and wire it into `read_lunate_row` and
      `row_infrastructure_failure` in `scripts/eval/swebench_run.py` and
      `scripts/eval/swebench_run_support.py`.
- [x] 2.3 Apply the same classifier to `scripts/eval/swebench_baseline.py` and
      `scripts/eval/swebench_freehand.py`, with focused tests.

## 3. Summary, gate and regression evidence

- [x] 3.1 Add tests in `tests/scripts/test_swebench_run.py` replaying the `framed-minimal` and
      `off-fresh` shape (exit 137, no exit-code, no patch) through the row reader and summary:
      classified `killed` naming SIGKILL, counted apart from unresolved, and the report names it;
      also assert an exit-code-file row is not infrastructure and #1205's zero-step rule still
      holds beside a killed row.
- [x] 3.2 Add a test in `tests/scripts/test_swebench_phases.py` proving the gate refuses a set
      holding a signal-killed arm with no delta and names the instance and arm.
- [x] 3.3 Render the signal beside the instance in `summary.md` and the gate section.

## 4. Docs, changelog and archive

- [x] 4.1 Update `eval/README.md` with the signal-kill classification, evidence and gate behaviour.
- [x] 4.2 Run the affected Python test classes with `python3 -m unittest` and the fast checks.
- [x] 4.3 Write `changes/<pr>.md` under `### Fixed`.
- [x] 4.4 `openspec validate killed-arm-infrastructure-failure --strict`, then
      `openspec validate --all --strict`.
- [x] 4.5 `openspec archive killed-arm-infrastructure-failure --yes` as the branch's last commit.
