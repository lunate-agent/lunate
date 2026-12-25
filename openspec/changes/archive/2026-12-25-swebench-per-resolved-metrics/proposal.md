## Why

A SWE-bench summary shows each arm's resolved count, spend and steps, but it does not put spend and steps per resolved instance beside them, so a report cannot show what a higher resolved count cost. The existing per-arm cost-per-resolve figure covers spend only; steps per resolved instance is missing.

## What Changes

- Record `spendPerResolved` and `stepsPerResolved` on every per-arm summary row, derived from the arm's own spend and step totals over the instance set that produced its resolved count.
- Report both values as undefined — `null` in `summary.json` and `undefined` in `summary.md` — when an arm resolved no instance, rather than as zero.
- Render both ratios per arm in the summary table, while keeping gate behavior for sets holding infrastructure failures unchanged (named instances, no delta).

## Capabilities

### New Capabilities

### Modified Capabilities

- `benchmark-harness`: the per-instance measurement and cost-per-resolved reporting requirement also reports steps per resolved instance and names the spend and step ratios explicitly, with zero-resolved arms rendered as undefined.

## Impact

- `scripts/eval/swebench_run_support.py` (`summarize_arm`, `render_markdown`)
- `scripts/eval/swebench_run.py` (merge re-derivation if an arm row lacks the ratios)
- `tests/scripts/test_swebench_run.py`
- `eval/README.md` and `docs` guidance for the SWE-bench summary fields
