## Why

The #1083 review found that both preflights enabled `semantic_search` with their own `--extra-tools`
flag. The product's launch flag replaces the prepared home's `tools.extra` list, so the probes could
report the tool as offered even when the home did not configure it — the exact failure the preflight
exists to catch (#1079 acceptance check 2).

## What Changes

- The tool-list and real-search probes of both harnesses stop passing any tool-selection flag. They
  compose the session from the prepared home alone, exactly as the sample session does, so the list
  they read and the tool they may call are the home's own composition.
- The tool-list probe keeps its deliberately unknown `--tools` name: it makes the product print the
  list it composed, before any model call, without narrowing that list.
- The real-search probe keeps its bounded prompt, wall clock and step limit but no longer narrows the
  registry, so a home that does not enable the tool fails the preflight instead of being masked.
- Tests settle the probe commands and the fake Lunate's tool composition: a probe that passes no
  `--extra-tools`, and a prepared home without `tools.extra` that fails before the first question.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the semantic-search preflight sessions compose their tool set from the prepared
  home with no tool-selection launch flag.
- `doc-search-eval`: the on-arm preflight sessions compose their tool set from the prepared home with
  no tool-selection launch flag.

## Impact

- `scripts/eval/swebench_run_support.py`: the tool-list and search probe commands.
- `scripts/eval/swebench_preflight.py`: the in-image probe script.
- `scripts/eval/doc_search.py`: the preflight docstring only; the commands come from the support module.
- `eval/README.md`, `docs/dev/eval/doc-search.md`: the probe contract.
- Python tests for the doc-search harness and the SWE-bench adapter; no product source change.
