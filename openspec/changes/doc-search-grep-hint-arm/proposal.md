## Why

The prose comparison (#1063, rerun in #1060) shows the hinted `semantic_search` arm beating the
unhinted off arm by five questions, but it cannot say whether the tool or the instruction found
them: the only arm that carries "locate the answer first" also carries the tool. A win for
`tool-on-hint` over `tool-off` is therefore ambiguous — an agent told to look something up first may
do better with `grep` alone, and no arm measures that.

The harness refuses the control that settles it, twice over: `run.json must name exactly the arms
tool-off, tool-on and tool-on-hint`, and `arm 'tool-off' is off but carries hint text`. The rule it
enforces is about the tool state, when what matters is what the hint points at.

## What Changes

- **A fourth arm, `tool-off-grep-hint`**, in `eval/doc-search/run.json`: `semantic_search` off, no
  prepared home, carrying a prompt hint that points at `grep`/`find` —
  "locate the relevant file first with grep before answering". It composes, runs and scores exactly
  like the other off arm; only its prompt differs.
- **The hint rule becomes a locator rule.** A hint names exactly one locator, `semantic_search` or
  `grep`/`find`. An off arm may carry a grep hint (it has `grep` and `find`); an off arm may not
  carry a hint that points at `semantic_search` (the tool is off); an arm whose role carries no hint
  may not add one. A hint that names neither locator, or both, is a definition error.
- **The arm set grows and keeps its required three.** `tool-off`, `tool-on` and `tool-on-hint` stay
  required, so a three-arm definition validates unchanged; `tool-off-grep-hint` is the fourth arm a
  definition may name, and no arm outside those four is accepted.
- **The summary records the locator beside the arm and in every question row.** Per arm: the hint
  text and the locator it names. Per question: the arm id, the hint and its locator, so the
  per-question flips off → grep-hint → semantic-hint read from one summary.
- `docs/dev/eval/doc-search.md` and `eval/README.md` describe the four arms, the locator rule and
  what the summary records.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `doc-search-eval`: the run definition may name the fourth `tool-off-grep-hint` arm; a hint is
  validated and reported by the locator it names rather than by the arm's tool state; the per-question
  and per-arm records carry the hint and its locator.

## Impact

- `scripts/eval/doc_search.py` — the arm set, the hint/locator validation, the summary rows and the
  rendered tables.
- `eval/doc-search/run.json` — the fourth arm.
- `tests/scripts/test_doc_search.py` — the four-arm definition, the locator rules and the harness run.
- `docs/dev/eval/doc-search.md`, `eval/README.md`.
- No product code, no public API, no NuGet package, no session format. The four-arm measurement
  itself needs live provider credentials and runs on the eval host.
