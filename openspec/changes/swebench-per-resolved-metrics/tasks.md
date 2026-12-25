## 1. Spec delta and tests

- [x] 1.1 Add a spec delta under `openspec/changes/swebench-per-resolved-metrics/specs/benchmark-harness/spec.md` for both per-resolved ratios and undefined rendering.
- [x] 1.2 Add tests in `tests/scripts/test_swebench_run.py` for spend and steps per resolved from arm totals, zero-resolved arms rendering undefined in JSON and markdown, and infrastructure-failure rows excluded from both ratios.

## 2. Implementation

- [x] 2.1 Add `spendPerResolved` and `stepsPerResolved` to `summarize_arm` computed from non-infrastructure-failure rows divided by the resolved count, with `null` when undefined.
- [x] 2.2 Render both ratios in `render_markdown`, showing `undefined` for an undefined value and keeping the existing `$/resolved` compatibility.
- [x] 2.3 Recompute the two ratios in `merge` for arm rows so merged summaries carry them.

## 3. Documentation and verification

- [x] 3.1 Document the new per-arm fields and undefined behavior in `eval/README.md`.
- [x] 3.2 Run the targeted SWE-bench tests and format the Python files.
- [ ] 3.3 Run `openspec validate --all --strict`, add the changelog fragment, and archive the change as the last commit.
