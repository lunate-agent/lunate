## Why

The previous preflight only proved that the prepared home did not produce the product's "not offered"
warning. It never proved that `semantic_search` was in the first session's tool list, and it never made
a real search, so an on arm whose search answered `HTTP 400` or returned no hits could still spend the
sample and record a number for a tool that did not work (#1083 review, acceptance check 2).

## What Changes

- Both harnesses inspect the first session's composed tool list with the prepared home and stop before
  sample spend unless `semantic_search` is listed.
- Both harnesses issue one real `semantic_search` call in the first instance's repo, through the JSON
  print path, and stop before sample spend unless the call returns at least one hit.
- A search call that fails, including `HTTP 400`, or returns an empty result set stops the run with the
  call's own error message instead of a generic preflight failure.
- A session whose probe never calls `semantic_search` also stops the run: warning absence alone is not
  enough to reach the sample.
- The preflight evidence (binding log, tool list, search trajectory) is kept under the run directory.
- The SWE-bench adapter's `--preflight` runs the same three probes in one instance image.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the semantic-search preflight now requires the tool list and one successful real
  search, not only the absence of the not-offered warning.
- `doc-search-eval`: the on-arm preflight now requires the tool list and one successful real search, not
  only the absence of the not-offered warning.

## Impact

- `scripts/eval/swebench_run_support.py`: shared preflight commands and probe prompt.
- `scripts/eval/swebench_support.py`: parsing of the composed tool list, search trajectory, hits and
  the tool's own error.
- `scripts/eval/swebench_preflight.py` and `scripts/eval/swebench.py`: three in-image probes and their
  validation.
- `scripts/eval/doc_search.py`: three local probes before the first question.
- `eval/README.md`, `docs/dev/eval/doc-search.md`: the preflight contract.
- Python tests for both harnesses and the adapter; no product source change.
