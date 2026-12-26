## Why

M1 (#1214) needs one committed run config that declares every arm it measures. No committed
config does: `run.json` carries three budget Lunate arms, `frontier.json` one frontier Lunate arm
plus the mini-swe-agent baseline, and `print-overlay.json` the `-p` overlay pair. The two arms M1
adds have no arm anywhere: the `small`-class overlay (#1213) is merged product with no eval arm
naming it, and FreeHand has a pin (`eval/swebench/freehand.json`) but no arm. This is a gap in
#1208's acceptance: FreeHand was required as a baseline arm but the run config never had to name
the arm, so it closed unpickable by a run.

## What Changes

- Commit `eval/swebench/m1.json` over the fixed 100-instance sample in
  `eval/swebench/instances.txt`, declaring exactly eight arms: Lunate base on
  `opencode-go/gpt-6-luna` and the budget model `opencode-go/deepseek-v4.1-flash`, Lunate
  `small`-class overlay on both models, mini-swe-agent on both models and FreeHand on both models.
- Add `promptClass` to SWE-bench Lunate arms and build its prepared home with the chat profile's
  `profiles.<id>.promptClass: small`, so the overlay arm runs the product's own setting rather than
  a harness flag.
- Give every arm the same shared limits from the definition's `limits`: a 50-step ceiling, one
  per-instance cost cap and one instance timeout. FreeHand's effective `max_turns` is the shared
  ceiling, overriding any value in the pin; the pin stays the single source of the FreeHand commit
  and version (`e4bfb390`, v0.1.6). Lunate receives `--max-steps`, mini-swe-agent its
  `agent.step_limit`, and all three arm tools the shared timeout and cost cap.
- Record each arm's `promptClass` beside its numbers and document the new definition, shared
  limits and class arm in `eval/README.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: a committed eight-arm M1 definition over `instances.txt`; a Lunate arm may
  name a `promptClass` whose prepared home sets `profiles.<id>.promptClass`; and every arm of a
  definition resolves one shared step ceiling, cost cap and instance timeout, with FreeHand's
  effective `max_turns` and the pin's version single-sourced from `eval/swebench/freehand.json`.

## Impact

- `eval/swebench/m1.json` — the committed eight-arm M1 run definition.
- `scripts/eval/swebench_run_support.py`, `scripts/eval/swebench_run.py`,
  `scripts/eval/swebench_baseline.py`, `scripts/eval/swebench_freehand.py`,
  `scripts/eval/swebench.py`, `scripts/eval/swebench_execution.py` — prompt-class validation and
  home, shared limits resolution and forwarding.
- `tests/scripts/` — acceptance tests for the eight pairs, shared limits, FreeHand step ceiling
  and prepared home.
- `eval/README.md`.
- No product (C#) code, public API, NuGet package or session-format change; no live model or
  container run in tests.
