## Why

The published SWE-bench sample is 50 instances, and the #1154 paired runs compared only 27 of them.
At that size ADR-0048's three-gain gate is inside the noise, and the report gives no test of whether
an observed gap could come from chance. The sample needs to be fixed at 100 committed instances, and
the paired report needs the McNemar statistic the gate has been missing.

## What Changes

- Grow `eval/swebench/instances.txt` from 50 to 100 instances: every 5th id in lexicographic order
  of the 500-instance Verified test split (indices 0, 5, 10, …, 495). This keeps every id of the
  previous 50-instance sample and every id of the 27 the #1154 runs compared, and the selection
  rule in the file header and `eval/swebench/run.json` records the new stride.
- For each paired overlay comparison, the summary and rendered report carry the discordant counts
  (gained, lost) and a paired McNemar result over the intersection of the two arms: the exact
  two-sided binomial p-value for small discordant counts and the continuity-corrected chi-square
  approximation for large ones.
- When one arm ran fewer instances than the other, the McNemar result uses only the shared
  intersection, and the report names the omitted instances.
- The ADR-0048 gate threshold (at least 3 gains, no more than 1 loss) and its wording do not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the pinned published subset becomes the 100 instances at stride 5 of the
  Verified split, and the paired gate report carries the discordant counts and McNemar result over
  the shared intersection, naming any omitted instances.

## Impact

- `eval/swebench/instances.txt`, `eval/swebench/run.json`
- `scripts/eval/swebench_run_support.py`
- `tests/scripts/test_swebench_run.py`, `tests/scripts/test_swebench_phases.py`
- `eval/README.md`
- No product source, public API, NuGet package or session-format changes.
