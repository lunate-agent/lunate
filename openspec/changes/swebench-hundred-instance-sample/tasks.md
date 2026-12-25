# Tasks

## 1. Pin the 100-instance sample (test first)

- [x] 1.1 Add a test in `tests/scripts/test_swebench_run.py` asserting the committed
      `eval/swebench/instances.txt` parses, holds 100 unique ids, equals the stride-5 rule over the
      official fixture, and includes every id of the previous 50 and the #1154 27.
- [x] 1.2 Replace `eval/swebench/instances.txt` with the stride-5 list and update
      `eval/swebench/run.json`'s selection rule; update the pinned definition test.

## 2. Paired McNemar result and omitted instances (test first)

- [x] 2.1 Add tests in `tests/scripts/test_swebench_phases.py` for hand-built pairs whose McNemar
      result equals an independently computed exact value and chi-square value.
- [x] 2.2 Add a test proving a short arm's statistic uses only the shared intersection and the
      rendered report names the omitted instances.
- [x] 2.3 Implement `mcnemar` and extend `print_overlay_gate` and `gate_section` with the
      discordant counts, the McNemar result and the omitted-instance names, leaving the gate rule
      and verdict wording unchanged.

## 3. Docs, changelog and archive

- [x] 3.1 Update `eval/README.md` for the 100-instance sample and the McNemar result.
- [ ] 3.2 Run the affected Python test classes with `python3 -m unittest` and the fast checks.
- [ ] 3.3 Write `changes/<pr>.md` under `### Development`.
- [ ] 3.4 `openspec validate swebench-hundred-instance-sample --strict`, then
      `openspec validate --all --strict`.
- [ ] 3.5 `openspec archive swebench-hundred-instance-sample --yes` as the branch's last commit.
