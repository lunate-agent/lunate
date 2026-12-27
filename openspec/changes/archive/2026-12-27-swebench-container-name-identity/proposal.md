## Why

The SWE-bench harness caps a container name at 63 characters by truncating the whole string,
including its arm suffix. On long instance ids the cap cuts inside that suffix, so two arms of the
same invocation derive the same name and the first instance fails before any model call. The
report-only stale-container pre-flight added in #1239 now exposes the collision as a hard stop,
which proves the truncation is the defect.

## What Changes

- Derive every sample and semantic-search pre-flight container name from a readable instance-id
  head plus a fixed-width, collision-resistant hash component that the 63-character cap cannot
  truncate, so every arm of one invocation computes a distinct name.
- Keep names stable for the same (instance, arm, model) so a stale container is still attributable
  to the run that made it, and keep the report-only stale-container pre-flight and its
  never-touch-other-containers rule unchanged.
- Update the adapter and FreeHand arm to pass the arm and model identity into the shared container
  naming helper; document the naming rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: container names are unique across arms and instances after the engine's
  truncation, recognisable by their readable instance head, and stable for the same instance,
  arm and model.

## Impact

- `scripts/eval/swebench_execution.py`, `scripts/eval/swebench_containers.py`,
  `scripts/eval/swebench_preflight.py`, `scripts/eval/swebench_run.py`,
  `scripts/eval/swebench.py`, `scripts/eval/swebench_freehand.py`.
- Python harness tests under `tests/scripts/` and `eval/README.md`.
- No product code, public API or dependency change.
