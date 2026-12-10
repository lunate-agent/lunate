# Run evidence - 1044-frontier-luna

The frontier comparison of card #1044 on the **opencode-go** subscription route: the Lunate arm
(`semantic-search-off`, all tools, no framing, no prepared home) and the **mini-swe-agent** baseline, both on
**`opencode-go/gpt-6-luna`**, over the 27 instances the #860 baseline attempted (`instances-1044.txt`).

- cap: $7.50 per arm-set (the comparison's ceiling is $15.00)
- launched through `~/.hermes/scripts/wall_e_eval.py` (hold written and the box woken before anything starts)
- the 10 instances the Lunate arm lost to failed image pulls are **substituted** with their rows from
  `1044-frontier-luna-rerun` (same model, same route); their `workDir` points into this tree, the rows come from
  that run id

## Headline - view B, the instances both arms ran

View B pairs only the instances where **both** arms have `steps > 0` - a zero-step row is a failure of the
harness or the account, not a run of the instance. Here that is **n = 25**.

- **Lunate 16 of 25; mini-swe-agent 16 of 25.**
- **Step ratio 2.76x** (Lunate 810 steps against the baseline's 293): the resolves come with more
  than double the churn.
- Flips: Lunate resolves 2 instance(s) the baseline does not (`astropy__astropy-12907, django__django-11790`); the baseline resolves 2 Lunate does not (`django__django-15128, django__django-15380`).

| instance | lunate | baseline |
| --- | --- | --- |
| `astropy__astropy-12907` | R 20 steps | . 19 steps |
| `astropy__astropy-14365` | . 36 steps | . 7 steps |
| `astropy__astropy-8707` | R 26 steps | R 21 steps |
| `django__django-11095` | R 28 steps | R 11 steps |
| `django__django-11211` | R 50 steps | R 17 steps |
| `django__django-11477` | . 50 steps | . 14 steps |
| `django__django-11790` | R 31 steps | . 13 steps |
| `django__django-12050` | R 26 steps | R 9 steps |
| `django__django-12308` | . 30 steps | . 9 steps |
| `django__django-12858` | R 20 steps | R 14 steps |
| `django__django-13128` | R 38 steps | R 12 steps |
| `django__django-13363` | R 50 steps | R 8 steps |
| `django__django-13568` | R 38 steps | R 14 steps |
| `django__django-13810` | R 27 steps | R 9 steps |
| `django__django-14034` | . 33 steps | . 11 steps |
| `django__django-14349` | R 16 steps | R 11 steps |
| `django__django-14559` | R 34 steps | R 10 steps |
| `django__django-14792` | . 22 steps | . 9 steps |
| `django__django-15128` | . 50 steps | R 11 steps |
| `django__django-15380` | . 50 steps | R 13 steps |
| `django__django-15572` | R 26 steps | R 10 steps |
| `django__django-15930` | R 29 steps | R 14 steps |
| `django__django-16145` | R 20 steps | R 10 steps |
| `django__django-16502` | . 41 steps | . 10 steps |
| `django__django-16667` | . 19 steps | . 7 steps |

## View A - all instances, as committed

- Lunate: **18/27** resolved, 860 steps, $0.2349
- mini-swe-agent: **16/26** resolved, 293 steps, $0.0841

## Cost and churn

Every benchmark report carries these beside the resolves: tokens in / out / cached from each arm's own trajectory,
wall time, model calls (the steps) and tool calls. Steps alone is not a report.

| arm | instances | resolved | tokens in | tokens out | cached | wall | model calls | tool calls | tool calls/step | spend |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Lunate | 27 | 18 | 6,066,823 | 101,371 | 4,693,537 | 29 min | 860 | 975 | 1.13 | $0.2349 |
| mini-swe-agent | 26 (one never ran) | 16 | 2,044,621 | 67,344 | 1,790,504 | 19 min | 293 | 339 | 1.16 | $0.0841 |

Lunate / mini-swe-agent: **tokens in 2.97x, tokens out 1.51x,
cached 2.62x, wall 1.52x, model calls
2.94x, tool calls 2.88x**.

The shape of the gap: **per model call the two arms send almost the same context** (7054
tokens against 6978) and issue almost the same number of tool calls per step
(1.13 against 1.16). Lunate does not send more per
turn or use tools more per turn - it takes **2.94x more turns**. Its cache hit rate is
lower (77% of input against 88%), which is
where the $0.23 against $0.08 comes from.

Source: `scripts/lunate_run_metrics.py` over the two summaries and each instance's `trajectory.jsonl` (Lunate) or
`baseline-<instance>.traj.json` (mini-swe-agent). No trajectory, no number: a row without one reads `n/a`.

## What is missing, and why

- **Lunate, main run (`1044-frontier-luna`):** as run it was 13/27, with **10 rows at
  `steps: 0`**, every one of them a django instance whose image pull failed three retries in a row
  (`could not pull official image ... check Docker connectivity`; the baseline arm pulled the same image
  successfully minutes later, and a sequential pre-pull of all ten succeeded - the failure was a transient pull,
  not the model or the harness). Those ten are the rows substituted from `1044-frontier-luna-rerun`.
- **mini-swe-agent:** as run 16/26 - the arm ran 26 of the 27 instances. Its one
  never-run instance (`django__django-17087`) has **no prediction and no spend**, and the arm reports
  `capReached: true` on $0.08 of $7.50: that is card #1132's defect (a row with no spend making the arm's cap
  flag fire), not a result. The row is therefore not committed - there is no prediction to commit.

## Cross-check only - never mixed

The OpenRouter attempt of 2026-12-09 (`1044-frontier-baseline`, `openrouter/anthropic/claude-opus-5.5`) is kept
only as a cross-check: the Lunate arm lost 14 of 27 instances to `HTTP 402` (no provider credit) and the baseline
stopped at 13 of 27 on its own accounting. Neither arm produced a usable comparison.

## The baseline's price for `gpt-6-luna`

mini-swe-agent bills through LiteLLM and aborts an instance it cannot price (`Cost must be > 0.0`). The price is
pinned in `~/swebench-860/litellm-models.json`, the registry the harness passes as
`model.litellm_model_registry` (`scripts/eval/swebench_baseline.py`) and LiteLLM loads through
`litellm.utils.register_model`:

| alias | input $/1M | output $/1M | cache read $/1M | source |
| --- | --- | --- | --- | --- |
| `opencode_go/gpt-6-luna` | 0.10 | 0.50 | 0.01 | `GET https://opencode.ai/inference/go/openai/v1/models`, the model's `cost.text` field, 2026-12-10 |

Every row the baseline scored carries a priced `spendUsd` and no `Cost must be > 0.0` appears in its logs - the
price took.

