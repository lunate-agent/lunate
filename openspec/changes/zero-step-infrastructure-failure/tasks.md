# Tasks

## 1. No-session infrastructure failure in the adapter and summary (test first)

- [x] 1.1 Add tests in `tests/scripts/test_swebench_infra.py` and
      `tests/scripts/test_swebench_adapter.py` proving an instance that ends with no session is
      classified as `no_session` infrastructure, a recorded rate-limit/limit keeps its
      classification, and an adapter row carries the failure.
- [x] 1.2 Add tests in `tests/scripts/test_swebench_run.py` proving a no-session row is counted
      separately from resolved and unresolved, excluded from an arm's resolved count, named in
      `summary.json` and `summary.md`, and makes the run report incomplete and exit nonzero.
- [x] 1.3 Unify no-session classification in one function called by the row classifier, summary
      fallback and baseline arm, with tests for a production row-to-summary flow, a started session
      and a completed baseline run.

## 2. Gate refusal on an infrastructure-failure set

- [x] 2.1 Add tests in `tests/scripts/test_swebench_phases.py` proving `print_overlay_gate` gives an
      incomplete verdict and names the missing instances, with no gain/loss delta, when either arm
      holds an infrastructure failure.
- [x] 2.2 Extend the rendered gate section to print the missing instances and no delta.

## 3. Stale-container pre-flight

- [x] 3.1 Add a test proving the container pre-flight reports a stale container name and its
      container id before the first sample instance starts.
- [x] 3.2 Implement `scripts/eval/swebench_containers.py` and call it from the orchestrator before
      any sample instance, writing its record under `preflight/containers/`.

## 4. Docs, changelog and archive

- [x] 4.1 Update `eval/README.md` with the no-session classification, incomplete run, gate refusal
      and container pre-flight.
- [x] 4.2 Run the affected Python test classes with `python3 -m unittest` and the fast checks.
- [x] 4.3 Write `changes/<pr>.md` under `### Fixed`.
- [x] 4.4 `openspec validate zero-step-infrastructure-failure --strict`, then
      `openspec validate --all --strict`.
- [x] 4.5 `openspec archive zero-step-infrastructure-failure --yes` as the branch's last commit.
