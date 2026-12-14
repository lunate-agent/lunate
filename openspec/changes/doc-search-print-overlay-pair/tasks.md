## 1. Tests first

- [ ] 1.1 Add a test that a semantic arm carrying `printOverlay: true` is refused, so the row cannot
      silently run as base.
- [ ] 1.2 Add a test that the `base`/`overlay` pair validates and that an unknown arm id is still
      refused; add the missing-base and mixed-kind refusals.
- [ ] 1.3 Add a test that two chat models in one definition are refused and that the two-model gate
      is two one-model pair definitions.
- [ ] 1.4 Add a harness test that the `overlay` arm's prepared home is
      `{"schemaVersion": 2, "printOverlay": true}`, the `base` arm has no home, both pass `--model`,
      no preflight runs, and the summary and markdown record the row.

## 2. The harness

- [ ] 2.1 Extend the arm set with `base` and `overlay` and teach `validate_definition` the two
      definition kinds (semantic comparison, print-overlay pair).
- [ ] 2.2 Give the `overlay` arm its prepared home through the SWE-bench twin's
      `print_overlay_home_files`, and `base` no home.
- [ ] 2.3 Record `printOverlay` in every question row and arm report and render an `Overlay` column
      in `summary.md`.

## 3. Docs and verification

- [ ] 3.1 Document the pair, its home and the two-definition expression of the two-model gate in
      `docs/dev/eval/doc-search.md`.
- [ ] 3.2 Run the doc-search tests and `openspec validate doc-search-print-overlay-pair --strict`.
- [ ] 3.3 Write the release-note fragment `changes/<pr>.md`.
- [ ] 3.4 Archive the change as the last commit.
