## 1. Probe commands

- [ ] 1.1 Remove the forced `--extra-tools semantic_search` (and the narrowing `--tools read`) from the shared tool-list and real-search commands.
- [ ] 1.2 Remove the same flags from the SWE-bench adapter's in-image probe script.

## 2. Tests

- [ ] 2.1 Make the doc-search fake Lunate compose its tool list from the home's `tools.extra` with the launch flag's replace semantics.
- [ ] 2.2 Assert the preflight commands pass no tool-selection flag, and that a home without `tools.extra` fails before the first question.
- [ ] 2.3 Assert the adapter's preflight script carries no `--extra-tools` and keeps the unknown-name tool-list probe.

## 3. Documentation and verification

- [ ] 3.1 Update `eval/README.md` and `docs/dev/eval/doc-search.md` for the home-composed tool set.
- [ ] 3.2 Update `changes/1083.md`.
- [ ] 3.3 Run the named Python tests, `openspec validate --all --strict`, and archive as the last commit.
