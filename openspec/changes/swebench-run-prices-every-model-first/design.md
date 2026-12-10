## Context

The SWE-bench orchestrator (`scripts/eval/swebench_run.py`) spends one cost cap across the Lunate arms
and mini-swe-agent. Two price paths exist today:

- A Lunate arm's single-model row is priced from the embedded catalog
  (`src/Lunate.Ai/models.json`, `model_pricing(CATALOG, arm_chat_model(model))`); a multi-model arm's
  row is the sum of the per-record `costUsd` the product stamped.
- A baseline row is the `instance_cost` mini-swe-agent reports, which LiteLLM computes from the
  registry the run definition names (`model.litellm_model_registry`,
  `eval/swebench/litellm-models.json`).

Neither path is checked before spend. A model missing from the catalog or the registry yields a row
with `spendUsd: None`, and `run_arm` turns that row into `capReached: true` — the accounting stop that
run `1044-frontier-baseline` reported as budget exhaustion. The run also has no way to pin a price:
`eval/swebench/litellm-models.json` is committed data, so a route whose model is not carried there can
only be run unpriced.

```
run.json ──arm models──┐
                       ├─ preflight_pricing ── record (per model: price, source)
src/Lunate.Ai/models.json ─┤                          │ missing? exit 1 naming arm + model
eval/swebench/litellm-models.json (+ run.json overrides) ┘
                       │
                       └─ baseline registry written to the run tree ── mini-swe-agent / LiteLLM
```

## Goals / Non-Goals

**Goals:**

- A model with no price refuses the run before the first instance, naming the arm and the model.
- An operator can pin a baseline alias's price in the run definition, and the pin is what LiteLLM
  bills from, not only what the pre-flight reads.
- An unpriced row can never set `capReached`; the summary states the cap's basis and the unpriced
  instances beside the flag.
- The resolution order is one rule for every arm, and the record under the run tree shows what was
  resolved and from where.

**Non-Goals:**

- Pricing a model from a live provider catalogue request. The pre-flight is offline by design; the
  catalog and the registry are the prices the harness already charges.
- Adding an `--allow-unpriced` operator flag. No operator flag exists today, so "a run whose model has
  no price does not start with a cap" holds without one; adding the escape hatch is a follow-up if a
  maintainer wants it.
- Changing how a semantic-search-on arm prices its embeddings records beyond a definition-declared
  rate: a role the definition prices itself is charged at that rate, and a record with no definition
  rate and no product-stamped price still makes the instance unpriced.
- Any product (C#) code or doc-search eval behaviour.

## Decisions

1. **One resolution rule per arm, in a new `scripts/eval/swebench_pricing.py`.** A Lunate model
   resolves from the arm entry's `pricing` first and the embedded catalog second; a baseline alias
   resolves from the registry the definition names. The orchestrator calls it once before the balance
   pre-flight and writes `preflight/pricing/pricing.json` beside the other pre-flight records. Keeping
   it out of `swebench_run_support.py` keeps both files under the ~300-line rule and lets the tests
   exercise resolution without the runner. Alternative considered: extend `model_pricing` in the support
   module — rejected because it would mix file-free helpers with validation and registry writing.

2. **An explicit entry uses the catalog's lane shape, not LiteLLM's.** `pricing` on an arm entry (and on
   a decision arm's nested `main`/`decision`) is `{input, output, cacheRead, cacheWrite}` in US dollars
   per million tokens, the shape `src/Lunate.Ai/models.json` and `priced_spend` already use. A baseline
   arm's entry is converted to LiteLLM's per-token keys under the alias the arm runs as when the registry
   is written, so the operator writes one shape and the harness converts at the boundary the baseline
   bills at.

3. **The baseline registry is materialized only when an arm pins a price.** With no pinned entry,
   `baseline_command` keeps pointing LiteLLM at the committed registry — no new file and no copy that
   could drift. With a pin, the arm writes the merged registry beside its own trajectory
   (`<run tree>/baseline/litellm-models.json`) and is billed from it, so the pin is effective rather
   than advisory, including in a test that calls the arm directly.

4. **The pre-flight covers the models the harness's cost model charges.** That is each Lunate chat
   model, a decision arm's decision model, a semantic-search-on arm's embeddings model, and each
   baseline alias. The embeddings model resolves like the other Lunate models — a `pricing` entry on
   its `embeddings` entry first, then the embedded catalog entry the arm's aggregator overlay copies
   the model's facts from (`openrouter/openai/text-embedding-3-small` reads
   `text-embedding-3-small`'s rates) — so the price recorded is the one the product charges the arm
   at. A model that resolves none refuses the run by name instead of being recorded as priced by
   records the pre-flight never saw.

5. **`capReached` only from priced spend.** `run_arm` keeps accumulating `spent` from priced rows (and
   the initial spend) and sets `capReached` only at the loop head when `spent >= cap`. An unpriced row
   still ends the arm — the spec's stop-before-the-next-instance rule — but sets no cap flag. The arm
   file and the merged summary gain `pricedSpendUsd`, `unpricedInstances` and `capBasis`; the rendered
   report prints the unpriced instances and the basis beside the cap line.

6. **The pre-flight covers the whole definition, whatever `--arm` selects.** A run definition with an
   unpriceable arm is broken configuration, and a baseline-only pass over it would otherwise start
   against a model the same file says it cannot price. A merge pass spends nothing and skips the check.

7. **A `pricing` entry is the rate the run accounts at, not only the rate the pre-flight reads.** A
   model the definition prices is charged at that entry from its usage records' token lanes: the
   trajectory's per-model records are grouped by model id, and a role the definition prices — chat,
   decision or embeddings — is priced from its lanes at the definition's rate instead of the `costUsd`
   the product stamped from the catalog it knows. Roles the definition does not price keep the stamped
   price, which is the catalog rate the pre-flight also read, so both paths agree. A semantic-search-on
   arm's generated overlay states the definition's rate for the same reason: the product and the run
   must agree about the price of the model they both charge. Alternative considered: refuse a
   definition price for a role the runtime cannot charge — rejected because the definition price is the
   operator's way to price a model the shipped catalog lacks, which is the case the card exists for.
   The chat role is the one `lunate_price` resolves, so a price a decision arm states on its `main`
   entry is the chat rate both the record and the row use. A row that also carries the arm's own
   `cost_limit_reached` event is still accounted from its records at the definition's rates, because
   that event is the arm's own figure and the cap must be compared against the accepted rate; the
   event's spend stands only where no definition-priced role has a record to charge, which is the
   behaviour a row without a definition price already had.

## Risks / Trade-offs

- [A new refusal breaks an existing run definition whose model the catalog does not price] -> The
  refusal names the arm, the model and the entry to add, and the `pricing` entry is the fix; the pinned
  `eval/swebench/run.json` models are all priced in the catalog, checked by a test.
- [The materialized registry drifts from the committed one] -> It is written per run under that run's
  tree from the committed file plus the definition's pins, so it records exactly what that run billed.
- [A pinned wrong price makes spend look smaller than it is] -> The pin is data in the run definition
  beside the alias it prices, so it is reviewable where the baseline's model is chosen, and the pre-flight
  record shows the source as the definition rather than the committed registry.
- [A semantic-search-on arm's embeddings model is unpriced] -> It resolves from the same catalog entry
  the arm's provider overlay copies, and a model the catalog does not carry refuses by name with the
  `pricing` entry that would price it — the arm is not refused for a model the product already charges.
- [A definition price and the product's catalog price disagree] -> The run accounts at the
  definition's rate because the pre-flight accepted it, and the overlay the arm's home carries states
  the same rate, so the trajectory's own record and the run's row cannot tell two prices.

## Migration Plan

No product migration. A run definition that already resolves every model keeps behaving the same; one
that does not now refuses at start instead of reporting a false cap stop. Committed run trees and their
summaries are evidence and are not rewritten; `merge` reads an arm file that predates `pricedSpendUsd`
by falling back to its `totalSpendUsd`.

## Open Questions

None that need a maintainer decision; the in-force ADRs (product/client boundary and the eval harness's
data-as-definition rule) are unaffected, and no new durable architecture decision is introduced.
