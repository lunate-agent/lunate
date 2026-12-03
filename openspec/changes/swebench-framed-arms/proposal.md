## Why

#860's Lunate arms resolve 7–9 of 50; the baseline — mini-swe-agent, the same model, the same
50-step limit — resolves 24 of 27. The step limit is not the difference: Lunate's resolvers land at
step 50, the baseline's finish in 8–35 steps (median ~17). What differs is what the agent is told to
do: mini-swe-agent ships a SWE-bench task template that names a workflow, the boundaries and a hard
stop, while the Lunate arms get the bare issue text.

The harness cannot express that comparison today. `eval/swebench/run.json` arms have no framing and
no tool selection, the adapter writes `<instance>/prompt.md` from the problem statement alone, and
the only tool restriction the harness can express is a prepared home — enough for
`semantic_search`, nothing else. The existing trajectories (2026-12-02, free) split the failure in
two: where Lunate finds the fix it keeps going long after it (a tail of 2–41 further steps, median
~9), and where it fails it spends all 50 steps in read/grep churn and never edits. A workflow
template attacks the churn; an explicit stop attacks the tail. Nobody has measured either.

The off arm also has to be re-run on #1088's fixed patch collector before the comparison is read:
15 of the baseline's 27 overlap instances hit that collector's Python 3.8 failure, so
`fifty-instance-off-baseline`'s empty patches are partly a harness artifact.

## What Changes

- **A committed SWE-bench task template** at `eval/swebench/framings/swebench-task-template.md`.
  Its comment names the template it is equivalent to — mini-swe-agent 2.4.6's
  `minisweagent/config/benchmarks/swebench.yaml` — and the file itself states the five-step
  workflow, the modify/do-not-modify boundaries and the hard stop, so "equivalent" is reviewable
  rather than asserted. `{{problem_statement}}` is the one placeholder the adapter substitutes; a
  template without it is refused before a container starts.
- **A definition arm may name its framing and its tool selection.**
  `eval/swebench/run.json` gains `framing` (a path relative to the definition) and `tools` (the
  exact list of tool names) on a Lunate arm. A `mini-swe-agent` arm naming either is refused.
- **The pinned definition becomes the framed comparison**: exactly three Lunate budget arms —
  `framed` (the template, all tools), `framed-minimal` (the same template, tools limited to
  `read`, `write`, `edit` and `bash`) and `off-fresh` (no framing, all tools, the existing off
  arm's configuration unchanged) — on the pinned 50 instances, under one US$3.00 cap. There is no
  third framed arm and no baseline arm re-run: the baseline's numbers are read from the committed
  `fifty-instance-baseline-3` summary.
- **The adapter gets `--framing` and `--tools`**: the framing renders the instance's `prompt.md`,
  and the tool selection is passed to the product's own `--tools` flag inside the image, so a
  restriction is the CLI's own selection rather than a harness-only filter. Without the flags the
  adapter behaves exactly as before: the bare issue text and the full tool set.
- **The summary carries both.** Every instance row and arm report records the `framing` and the
  `tools` it ran with, and `summary.md` gains a column for each, so the three arms' comparison
  reads from one summary; an unframed arm records `none`, an unrestricted arm `all tools`.
- `eval/README.md` documents the three arms, the framing file, the two adapter flags and what the
  summary records.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the published run definition may name a committed framing file and an exact
  tool selection per Lunate arm; the pinned definition is the framed/framed-minimal/off-fresh
  comparison under a US$3.00 cap; the adapter renders a framed prompt and passes the arm's tool
  selection to the product's `--tools`; and every summary row records the framing and tool
  selection it ran with.

## Impact

- `eval/swebench/framings/swebench-task-template.md` (new), `eval/swebench/run.json`.
- `scripts/eval/swebench.py`, `scripts/eval/swebench_execution.py`,
  `scripts/eval/swebench_run_support.py`, `scripts/eval/swebench_run.py`.
- `tests/scripts/test_swebench_adapter.py`, `tests/scripts/test_swebench_adapter_preflight.py`,
  `tests/scripts/test_swebench_arms.py`, `tests/scripts/test_swebench_run.py`.
- `eval/README.md`.
- No product (C#) code: `--tools` is already the CLI's own flag. No public API, no NuGet package,
  no session format. Docker, live credentials and the three-arm measurement stay on the run host;
  the harness change is exercised with a fake adapter and fake Docker, as before.
