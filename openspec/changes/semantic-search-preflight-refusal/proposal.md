## Why

`#1082` fixed `#1080`: an enabled optional tool whose usage cannot bind now refuses the startup
(`semantic_search is enabled in 'tools.extra' but ...`, exit 2, no model request) instead of being
dropped with a warning. Both benchmark preflights were written against the removed warning — they
recognise the on arm's binding check by the line `semantic_search is enabled but ...` — so after the
merge their binding probe no longer names the failure an on arm actually hits, and the specs they
were archived under describe a product message that no longer exists.

## What Changes

- The shared semantic-search probe helpers of both harnesses recognise the product's startup refusal
  instead of the removed not-offered warning: the line that names the enabled tool and its unusable
  embeddings usage, or the nonzero exit that carries it, fails the arm's binding check with that line
  as the reason.
- The doc-search harness and the SWE-bench adapter report a refused on arm the same way they report
  the other failed probes: exit nonzero, name the arm and the product's own line, start no question
  or instance.
- The two harness specs say what the check observes now: a startup that neither refuses nor leaves
  the tool out of the composed list, not the absence of a warning the product no longer prints. The
  adapter's `--preflight` scenario describes the three probes and the startup refusal, not an exit
  "by the warning result".
- No product behaviour changes; the harness follows `#1082`'s refusal.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the semantic-search preflight's binding check recognises the product's startup
  refusal of an on arm whose `usages.embeddings` cannot bind.
- `doc-search-eval`: the on-arm preflight's binding check recognises the same startup refusal.

## Impact

- `scripts/eval/swebench_support.py`, `scripts/eval/swebench.py`, `scripts/eval/swebench_run_support.py`:
  the refusal helper, the preflight message and the `--preflight` help text.
- `scripts/eval/doc_search.py`: the binding and search probe failure messages and the docstring.
- `docs/dev/eval/doc-search.md`, `eval/README.md`: the binding check's description.
- Python tests for both harnesses; no product source or C# test change.
