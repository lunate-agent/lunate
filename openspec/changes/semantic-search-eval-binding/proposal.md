## Why

Both semantic-search "on" arms ran with a prepared home that could not bind its embeddings profile, so
the product correctly declined to offer the tool and every "on" number measured the same bash+read
agent as its "off" arm (#1060, #860, #1028). The JSON print path hides the "not offered" warning, so the
runs ended with a plausible number instead of a failure.

## What Changes

- The generated benchmark home's provider entry carries every family URL derived from the repository
  provider preset, including `baseUrls.openai-chat` when the preset's default URL lives only in its
  `baseUrl` shorthand.
- The generated home also carries a user `models.json` overlay for an embeddings model the embedded
  catalog does not list, so the pinned `openrouter/openai/text-embedding-3-small` profile resolves
  instead of failing as an unknown model. The adapter copies that optional file beside the home's
  settings and provider store.
- The adapter copies the prepared home into each instance's mounted run directory, and into the
  preflight directory, so the in-image `LUNATE_HOME` actually reads the files instead of only the
  run root holding them.
- Both harnesses run a semantic-search preflight before sample spend: an "on" arm whose probe session
  reports the product's "not offered" warning fails the run with the arm name and warning, and the
  sample is not started.
- A test resolves the generated on home through the product's `EmbeddingsBinding` path, and the
  pinned definition's provider entry declares both the chat and System One family URLs.
- Documentation records the derived provider entry, the model overlay and the preflight contract.

No product (C#) behaviour changes: the CLI already warns and declines the tool correctly. The JSON
path dropping that warning remains #1080.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the prepared on home resolves its embeddings binding from preset-derived family
  URLs, may carry a user model catalog, and the run preflights the tool before spending the sample.
- `doc-search-eval`: the on arms' prepared home resolves the same way and the harness preflights the
  tool before the first question.

## Impact

- `scripts/eval/swebench_run_support.py`, `scripts/eval/swebench_run.py`, `scripts/eval/swebench.py`,
  `scripts/eval/swebench_execution.py` or a small preflight module, and `scripts/eval/doc_search.py`.
- `eval/doc-search/run.json` and `eval/swebench/run.json` keep their pinned arms and models; the
  embeddings model stays the OpenRouter route.
- Tests under `tests/scripts/` and the C# embeddings-usage test, with a generated-home fixture under
  `tests/fixtures/`.
- `eval/README.md`, `docs/dev/eval/doc-search.md` and the changelog fragment.
