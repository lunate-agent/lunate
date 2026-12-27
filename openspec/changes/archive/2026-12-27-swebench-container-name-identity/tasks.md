## 1. Unique container names (test first)

- [x] 1.1 Add tests that `container_name()` over the committed 100 instances × all eight M1 arms
      produces unique names none over 63 characters, that the recorded `matplotlib__matplotlib-20488`
      `lunate-small-class-gpt-6-luna` / `freehand-gpt-6-luna` pair differs, and that the same
      (instance, arm, model) yields the same name across calls.
- [x] 1.2 Change `container_name` and `preflight_container_name` to keep a readable instance head
      and a fixed-width hash over (instance, arm, model) that truncation cannot cut, and carry the
      arm/model identity through `swebench_run.py`, `swebench.py`, `swebench_containers.py`,
      `swebench_preflight.py` and `swebench_freehand.py`.
- [x] 1.3 Keep the stale-container pre-flight report-only and its collision refusal working with
      the new names; update existing harness tests for the new signature.

## 2. Docs, verification and archive

- [x] 2.1 Document the container-name identity rule in `eval/README.md`.
- [x] 2.2 Run the touched Python test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [x] 2.3 Write `changes/<pr>.md` under `### Development` and archive the change as the last
      commit.
