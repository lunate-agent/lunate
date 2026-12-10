# Run evidence - 1044-frontier-luna

The frontier comparison of card #1044 on the **opencode-go** subscription route: the Lunate arm
(`semantic-search-off`, all tools, no framing, no prepared home) and the **mini-swe-agent** baseline, both on
**`opencode-go/gpt-6-luna`**, over the 27 instances the #860 baseline attempted (the `subset` both summaries
carry).

- cap: $7.50 per arm-set (the comparison's ceiling is $15.00)
- launched through the lane's eval wrapper on the run host — a script outside this repository, so it is named
  here and not linked — which takes the hold and wakes the box before anything starts
- the 10 instances the Lunate arm lost to failed image pulls are **substituted** with their rows from
  `1044-frontier-luna-rerun` (same model, same route); they are listed with the rows that were folded in below

## The run's definition, and its allowance check

The run was launched from a config on the run host, outside this repository. That config named no
`providerBalance`, so the pre-flight printed

    swebench-run: provider balance not checked for 'opencode-go': run.json names no providerBalance endpoint for 'opencode-go'

and the run started without an allowance check. The definition is now committed as
`eval/swebench/frontier.json`, in the shape of `run.json`: the two arms over the same 27 instances
(`instances.txt` here), `providerBalance` naming the opencode-go quota endpoint, and the baseline alias's
price pinned in the definition because the committed registry carries no `opencode_go/gpt-6-luna` entry. A
repeat run passes `--config eval/swebench/frontier.json` — the run host's launch wrapper names that file (or
carries the same `providerBalance` block) instead of the config this run used — and its pre-flight then
records and prints, before the first instance,

    swebench-run: provider balance for 'opencode-go': 5% of the rolling quota remaining at https://opencode.ai/inference/go/v1/usage resets at 2026-12-10T09:00:00Z against the $7.50 cap

instead of the unchecked line above. `test_the_committed_frontier_definition_records_the_quota_it_reads`
reads that from the committed file as it stands, and
`test_the_frontier_definition_without_its_endpoint_is_recorded_unchecked` removes the endpoint while keeping
the opencode-go arms and asserts the unchecked record and its reason.

## Headline - view B, the instances both arms ran

View B pairs only the instances where **both** arms have `steps > 0` — a zero-step row is a failure of the
harness or the account, not a run of the instance. Here that is **n = 25**.

- **Lunate 16 of 25; mini-swe-agent 16 of 25.**
- **Step ratio 2.76x** (Lunate 810 steps against the baseline's 293): the same resolves at nearly three times
  the churn.
- Flips go both ways, two each: Lunate resolves `astropy__astropy-12907` and `django__django-11790`, the
  baseline resolves `django__django-15128` and `django__django-15380`.

At n = 25 one instance is four percentage points, so parity here is parity on a small sample: it does not
settle which arm is better on the instances the two arms disagree about.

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

Both totals are the priced sum of the committed rows. The Lunate arm's own `spendUsd` aggregate ($0.137854)
covers the main run's rows only, so the sum over all 27 committed rows is the comparable figure; the ten
substituted rows carry the spend of the rerun. The baseline's priced rows sum to $0.0841, and one row
(`django__django-17087`) carries no spend at all, which is why its top-level `totalSpendUsd` is `null` while
`capReached` fires on $0.08 of $7.50 — card #1132's defect, not a result.

## What is committed here

| Path | Contents |
| --- | --- |
| `semantic-search-off.summary.json` | The Lunate arm's 27 rows as committed: resolved, steps, spend, seconds, tokens, `hasPatch`, `failure` and `workDir`, with the ten rerun rows folded in. |
| `instances.txt` | The run's 27-instance sample, the list its summaries carry as `subset`; `eval/swebench/frontier.json` names it as its `instancesFile`. |
| `semantic-search-off.as-run.json` | The same arm as it ran, before the fold-in: 13/27, 539 steps, ten rows at `steps: 0` (the failed image pulls below). Kept so the two views can be told apart; those ten rows record the failed pull, so an as-run row's `hasPatch`/`resolved` disagree with the rerun evidence its `workDir` names — the summary is the file to read a result from. |
| `baseline.summary.json` | The baseline arm's 26 rows. |
| `baseline.as-run.json` | The same 26 rows as run, before the arm-level `spendUsd` and `costPerResolvedUsd` were filled in from the priced rows (`null` there, `0.084148` and `0.0053` in the summary). |
| `lunate/semantic-search-off-<instance>/` | One directory per Lunate row, one `predictions.jsonl` (the exact `model_patch` the official harness scored) and one `report.json` (that instance's official verdict). The ten rerun rows' directories hold the rerun's evidence. |
| `baseline/` | The baseline arm's evidence root: the directory every one of the 26 baseline rows names as its `workDir`, because mini-swe-agent writes one evidence directory for the whole arm. It holds `predictions.jsonl` (the 26 lines the run submitted, in row order) and `report.json` (the one official record that was retained — see below). |
| `views.md` | Both views as a compact table. |

## What is not retained

The baseline arm's per-instance official verdicts did not survive the run host. `baseline/report.json`
holds `astropy__astropy-14365`'s record — `patch_exists: true`, `resolved: false`, which agrees with its row —
and the other 25 instances' `report.json` files are **not in this checkout and are not reconstructed** here.
For those 25 the record is the row in `baseline.summary.json`, so the arm's 16/26 cannot be re-derived from
the committed official reports for 15 of its resolved instances. `astropy__astropy-14365` is the one row
whose committed report can be checked against it, and it agrees. Because all 26 baseline rows name the same
directory, a reader who follows any row's `workDir` reaches the 26 submitted predictions and
`astropy__astropy-14365`'s verdict — and no other instance's official record.

The Lunate arm's per-instance evidence is complete: all 27 rows have both files.

## The rerun's rows — run id `1044-frontier-luna-rerun`

Those ten instances ran again under their own run id; their rows below are what the fold-in put into
`semantic-search-off.summary.json`, and their `workDir` in this tree holds the rerun's prediction and official
report. The rerun's own summary is not committed separately, so this table is its record.

| instance | resolved | steps | spend $ | collector exit |
| --- | --- | --- | --- | --- |
| `django__django-14034` | no | 33 | 0.008518 | 0 |
| `django__django-14349` | yes | 16 | 0.003426 | 0 |
| `django__django-14559` | yes | 34 | 0.008011 | 0 |
| `django__django-14792` | no | 22 | 0.009592 | 0 |
| `django__django-15128` | no | 50 | 0.018407 | 0 |
| `django__django-15380` | no | 50 | 0.015129 | 0 |
| `django__django-15572` | yes | 26 | 0.006242 | 0 |
| `django__django-15930` | yes | 29 | 0.010282 | 0 |
| `django__django-16145` | yes | 20 | 0.005037 | 0 |
| `django__django-16502` | no | 41 | 0.012451 | 0 |

## What is missing, and why

- **Lunate, main run (`1044-frontier-luna`):** as run it was 13/27, with **10 rows at
  `steps: 0`**, every one of them a django instance whose image pull failed three retries in a row
  (`could not pull official image ... check Docker connectivity`; the baseline arm pulled the same image
  successfully minutes later, and a sequential pre-pull of all ten succeeded — the failure was a transient pull,
  not the model or the harness). Those ten are the rows substituted from `1044-frontier-luna-rerun` above.
- **mini-swe-agent:** as run 16/26 — the arm attempted 26 of the 27 instances.
  - `matplotlib__matplotlib-22719` never ran: the arm has no row for it, so nothing is committed for it.
  - `django__django-17087` ran and submitted nothing: its row is `steps: 0`, `hasPatch: false`,
    `failure: baseline run failed`, `spendUsd: null`, and its committed line in `baseline/predictions.jsonl`
    is the empty prediction. That null spend is what makes the arm report `capReached: true` on $0.08 of
    $7.50 — card #1132's defect, not a result.

## Cross-check only — never mixed

The OpenRouter attempt of 2026-12-09 (`1044-frontier-baseline`, `openrouter/anthropic/claude-opus-5.5`) is kept
only as a cross-check: the Lunate arm lost 14 of 27 instances to `HTTP 402` (no provider credit) and the baseline
stopped at 13 of 27 on its own accounting. Neither arm produced a usable comparison.

## The baseline's price for `gpt-6-luna`

mini-swe-agent bills through LiteLLM and aborts an instance it cannot price (`Cost must be > 0.0`). The price is
pinned in the LiteLLM model registry the harness passes as `model.litellm_model_registry`
(`scripts/eval/swebench_baseline.py`, which hands it `eval/swebench/litellm-models.json`) and LiteLLM loads
through `litellm.utils.register_model`. This run's registry was the #860 box's own and is not committed; the
entry it carried is this table, and the committed registry is where a future arm's entry belongs:

| alias | input $/1M | output $/1M | cache read $/1M | source |
| --- | --- | --- | --- | --- |
| `opencode_go/gpt-6-luna` | 0.10 | 0.50 | 0.01 | `GET https://opencode.ai/inference/go/openai/v1/models`, the model's `cost.text` field, 2026-12-10 |

Every row the baseline scored carries a priced `spendUsd` and no `Cost must be > 0.0` appears in its logs — the
price took.
