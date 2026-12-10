## 1. Tests first

- [x] 1.1 Add `tests/scripts/test_swebench_pricing.py`: a Lunate model resolves from an explicit
      `pricing` entry before the catalog; a catalog price resolves when the entry declares none; a model
      in neither raises with the arm and the model named; a baseline alias resolves from the registry the
      definition names; a baseline arm's `pricing` pins an alias the committed registry omits and the merged
      registry carries LiteLLM's per-token lanes; an embeddings model resolves from its `pricing`
      entry or the catalog entry its aggregator overlay copies, and one that resolves none refuses
      by name.
- [x] 1.2 Add an orchestrator test: a config naming a model with no price fails the pre-flight with the
      model and arm named, exits nonzero, writes no instance row, no summary and no baseline registry.
- [x] 1.3 Change the two unpriced-row `run_arm` tests (`test_an_unpriced_instance_stops_the_run_and_leaves_the_total_unknown`,
      `test_an_unpriced_baseline_instance_stops_the_baseline_arm`) to assert `capReached` is false,
      `pricedSpendUsd` is the priced sum, `unpricedInstances` names the row and `capBasis` is
      `priced rows only`.
- [x] 1.4 Add a `summarize_arm`/`render_markdown` test: a summary with one unpriced row and priced spend
      below the cap renders the unpriced instance and the cap basis beside the cap line and does not
      print the cap-reached sentence.
- [x] 1.6 Add an orchestrator test: a semantic-search-on arm whose embeddings model has no price
      refuses the pre-flight, names the model, starts no instance and writes no summary.

## 2. Price resolution

- [x] 2.1 Add `scripts/eval/swebench_pricing.py` with the lane constants, the explicit-entry reader, the
      catalog lookup, the registry lookup, the per-model price records and the merged baseline registry.
- [x] 2.2 Validate a `pricing` entry as the pre-flight reads it, naming the arm and the lane when one
      is not a non-negative number or the entry names no input/output rate.

## 3. Pre-flight and the cap

- [x] 3.1 Add `preflight_pricing` to `swebench_run.py`, call it from `main` before the balance pre-flight
      for every pass except `merge`, and write `preflight/pricing/pricing.json`.
- [x] 3.2 Price a Lunate row through the resolved arm price so an explicit `pricing` entry is what the
      harness actually charges.
- [x] 3.3 Stop an unpriced row from setting `capReached`; add `pricedSpendUsd`, `unpricedInstances` and
      `capBasis` to the arm file, the arm summary and the merged summary.
- [x] 3.4 Pass the pinned registry to `baseline_command` and render the unpriced instances and the cap
      basis beside the cap line in `summary.md`.

## 4. Docs and gates

- [x] 4.1 Document the price pre-flight, the `pricing` entries, and the cap basis
      in `eval/README.md`.
- [x] 4.2 Run the touched test classes, `openspec validate swebench-run-prices-every-model-first
      --strict`, and `dotnet csharpier check .`.
- [x] 4.3 Add the change line to `changes/<pr>.md` and archive the change as the last commit.
- [x] 4.4 Rework after review: an embeddings model resolves from its `pricing` entry or the catalog
      entry its aggregator overlay copies, and refuses by name when it resolves none, with a
      resolution test, an explicit-entry test, a refusal test and an orchestrator refusal test.
- [x] 4.5 Rework after review: the price pre-flight resolves every model the definition names,
      whatever `--arm` selects, with a selected-arm refusal test in each direction and the delta's
      whole-definition clause and scenario.
- [x] 4.6 Rework after review: a `pricing` entry is the rate the run accounts at — a definition-priced
      role is charged from its own record lanes, the generated embeddings overlay states that rate, with
      a per-role spend test, an embeddings spend test, an end-to-end row test, an overlay test and the
      delta's charged-rate clause and scenario.
- [x] 4.7 Rework after review: the nested `main` price is the chat price — `_lunate_record` reads the
      chat rate `lunate_price` resolves, so a decision arm priced only on `main` neither refuses the
      pre-flight nor records as catalog — with a resolution test, an arm-entry-wins test and an
      orchestrator test that starts the sample and names the definition as the source.
- [x] 4.8 Rework after review: `arm_instance_spend` charges a definition-priced role from its usage
      records' token lanes before it considers the arm's cost-limit event, so the spend the cap
      compares is the accepted rate, keeping the event for roles no entry prices and for a priced role
      that carries no record — with a single-model limit-event test, a decision-role limit-event test, a
      no-record fallback test, an end-to-end row test and a cap-level test, plus the delta's clause and
      scenario.
