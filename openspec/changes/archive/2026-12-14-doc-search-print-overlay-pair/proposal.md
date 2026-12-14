## Why

ADR-0048 decision 6's gate needs a paired measurement of the `-p` mode overlay on both the prose
and the code sample. The SWE-bench half can express that pair (`printOverlay` on one arm, its own
prepared home, an off arm that differs only in the row); the doc-search half cannot: an arm carrying
`printOverlay: true` gets no prepared home, the arm names are closed to the five semantic arms, and a
definition names one chat model. The prepared #1154 run configs (`base`/`overlay`) therefore do not
validate, and the overlay arm would silently run as its base.

## What Changes

- The doc-search definition gains a second kind: a print-overlay pair named `base` and `overlay`.
  `base` runs with no prepared home; `overlay` runs with the SWE-bench twin's own home, a user
  settings file carrying `{"schemaVersion": 2, "printOverlay": true}` and nothing else.
- The pair is a closed set of its own: a definition names either the three required semantic arms
  (plus the two optional ones) or exactly `base` and `overlay`. Mixing the two kinds, an overlay arm
  without its base (or the reverse), a `printOverlay` row on a semantic arm, and an unknown arm id
  are refused.
- The definition still names one chat model and one credential: the two-model gate is expressed as
  two definitions, one per model, which is how the prepared #1154 configs are already written.
- Every question row and every arm report records the `printOverlay` state, and `summary.md` gains
  an `Overlay` column, so a base/overlay pair reads side by side.
- The committed `eval/doc-search/run.json` stays the five-arm semantic definition; the guide gains
  the pair's definition shape and how it is run.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `doc-search-eval`: the definition may name the `base`/`overlay` print-overlay pair, the overlay
  arm's prepared home is the `printOverlay` row, and the summary records the row per question and
  per arm.

## Impact

- `scripts/eval/doc_search.py` (arm names, validation, prepared home, summary rows).
- `tests/scripts/test_doc_search.py` (pair validation and home tests).
- `docs/dev/eval/doc-search.md` (the pair and how the two definitions express two models).
- Reuses `print_overlay_home_files` from `scripts/eval/swebench_run_support.py`; no new dependency,
  no product code and no session-format change.
