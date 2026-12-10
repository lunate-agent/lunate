## Why

Run `1044-frontier-baseline` (2026-12-09) stopped its mini-swe-agent arm after 13 of 27 instances and
wrote `capReached: true`, `shortArms: ["baseline"]`, `failed: true` and a `$7.50` cap — against
`$1.3356` of priced rows and one row listed in `unpricedInstances`
(`django__django-13568`, `baseline run failed`). The arm's model, `openrouter/anthropic/claude-opus-5.5`,
had no price in the cost model the arm bills from, and the orchestrator turned an unpriced row into cap
exhaustion. The cap was never reached by any priced measure: the run stopped for an accounting reason
and the summary read it as a budget stop, so the arm's shortfall was blamed on the model's spend.

The same shape recurs on the opencode-go route as soon as its price is not pinned: a model the price
registry does not carry becomes an unpriced row, and an unpriced row becomes a false cap stop.

## What Changes

- **Every priced model is resolved before the run starts.** A new pre-flight resolves the price of every
  model the harness charges — each Lunate arm's chat model, a decision arm's decision model, a
  semantic-search-on arm's embeddings model (from the catalog entry its aggregator overlay copies), and
  each baseline arm's LiteLLM alias from the registry the definition names — and refuses to start, naming
  the arm and the model, when one has no price. The refusal says which entry to add. `Unpriced model`
  becomes a pre-flight failure, never a runtime surprise.
- **A baseline price can be pinned in the run definition.** A baseline arm's `pricing` entry states the
  per-token rates for the alias it runs as, and the orchestrator writes the registry LiteLLM reads from
  the committed registry plus those entries, so the opencode-go route is priced by configuration instead
  of by luck.
- **A definition's price is the price the run charges.** A `pricing` entry the pre-flight accepts is
  also the rate the run accounts at: a decision arm's decision model and a semantic-search-on arm's
  embeddings model are charged at the definition's rate from their usage records' token lanes, so a
  model priced only by the definition cannot pass the pre-flight and then surface as an unpriced row or
  be charged at a different catalog rate. The embeddings overlay an arm's prepared home carries states
  the same rate.
- **An unpriced row never reads as cap exhaustion.** The arm still stops before the next instance and the
  run total is still reported as unknown, but `capReached` is set only when priced spend actually reached
  the cap. The summary carries `pricedSpendUsd`, `unpricedInstances` and `capBasis: "priced rows only"`,
  and `summary.md` prints the unpriced instances beside the cap line, so the report says why the arm is
  short.
- `eval/README.md` documents the price pre-flight, the `pricing` entries and the cap basis.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: a run resolves every priced model before it starts and refuses an unpriced one by
  name; an unpriced row no longer counts as cap exhaustion, and the summary records the cap's basis and
  the unpriced instances beside `capReached`.

## Impact

- `scripts/eval/swebench_pricing.py` (new) — price resolution for a Lunate arm, a decision arm, a baseline
  alias, the explicit `pricing` entries and the registry merge.
- `scripts/eval/swebench_run.py` — the price pre-flight before the balance pre-flight, the pricing record
  under the run tree, the cap flag and the priced-spend/unpriced fields on the arm file, and the merged
  summary.
- `scripts/eval/swebench_run_support.py` — `pricedSpendUsd` on an arm summary, the rendered unpriced
  line, the per-model trajectory records and the rate a definition-priced role is charged at, and the
  overlay's stated price.
- `scripts/eval/swebench_baseline.py` — the registry path the definition resolves, so a pinned price
  reaches LiteLLM.
- `tests/scripts/` — the refusal, the resolution order, an unpriced row that is not cap exhaustion and the
  rendered summary.
- No product (C#) code, no public API, no new NuGet package, no session-format change. Docker and live
  credentials stay on the run host: the change is exercised with fake runners and local fixtures.
