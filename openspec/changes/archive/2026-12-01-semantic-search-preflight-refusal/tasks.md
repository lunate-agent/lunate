## 1. The refusal helper

- [x] 1.1 Replace the shared not-offered-warning helper with a startup-refusal helper that matches `semantic_search is enabled in 'tools.extra' but` and names it in the tool-list check.
- [x] 1.2 Apply it in `swebench.py`'s `preflight_failure` (binding and search logs) and in `doc_search.py`'s binding and search probes, reporting the product's line and the arm.
- [x] 1.3 Drop the now-dead warning import from `swebench_run_support.py` and the stale "not-offered" wording from the adapter's `--preflight` help.

## 2. Tests

- [x] 2.1 Make the doc-search fake Lunate print the current refusal and exit 2 when its home cannot bind, and assert the harness names the line before the first question.
- [x] 2.2 Feed the SWE-bench adapter's fake preflight log the current refusal and assert it stops the sample with that line; update the arms fake's preflight failure text.
- [x] 2.3 Run `test_doc_search.py`, `test_swebench_adapter_preflight.py`, `test_swebench_arms.py`, `test_swebench_adapter.py` and `test_swebench_run.py`.

## 3. Documentation and archive

- [x] 3.1 Update `docs/dev/eval/doc-search.md` and `eval/README.md` for the refusal-based binding check.
- [x] 3.2 Update the adapter's `--preflight` scenario in the benchmark-harness delta so it describes
  the three probes and the startup refusal instead of the removed warning result.
- [x] 3.3 Update `changes/1083.md`.
- [x] 3.4 Run `openspec validate --all --strict`, then archive as the last commit.

