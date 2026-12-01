## 1. Shared probe commands and parsing

- [x] 1.1 Add the tool-list probe, real-search probe, prompt and limits to the evaluator support module.
- [x] 1.2 Add parsing of the composed tool list and of a JSON search trajectory: no call, unknown tool, error output, empty result, and at least one hit.

## 2. Doc-search preflight

- [x] 2.1 Run the binding, tool-list and real-search probes before the first question of an on arm, keeping their logs under the run directory.
- [x] 2.2 Add tests for a missing tool, an `HTTP 400` result, an empty result, a probe that never calls the tool, and the passing path.

## 3. SWE-bench preflight

- [x] 3.1 Run all three probes in one instance container and return each probe's log, output and exit code.
- [x] 3.2 Validate the three probe results in the adapter and fail with the arm, instance and the search's own error.
- [x] 3.3 Add adapter tests for the passing path, a missing tool list entry, an empty result and an `HTTP 400` result.

## 4. Documentation and verification

- [x] 4.1 Update `eval/README.md` and `docs/dev/eval/doc-search.md` for the tool-list and real-search checks.
- [x] 4.2 Update `changes/1083.md`.
- [x] 4.3 Run the named Python tests, CSharpier, `openspec validate --all --strict`, and archive as the last commit.
