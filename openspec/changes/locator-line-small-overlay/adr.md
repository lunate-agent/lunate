# ADR review — locator-line-small-overlay

ADR review completed for this change. The durable architecture this change implements is already
recorded and in force; no new repository-level ADR was created.

## In-force context reviewed

- [`adr/0048-prompt-overlays.md`](../../../adr/0048-prompt-overlays.md) — the prompt as a minimal
  base plus a class overlay, an optional family tweak and a mode overlay; the class is a profile
  setting; a shipped layer ships only with a paired measurement. This change implements the class
  overlay layer and the locator line, and nothing else of that record.
- [`adr/0003-...`](../../../adr) — the loop owns tool execution and the request it builds; prompt
  composition stays inside it. Not touched.

## Decisions not carried into an ADR

- The class-overlay composition shape, the `promptClass` key and the fifth doc-search arm are the
  implementation of ADR-0048, not a new commitment: another change can replace them without
  revisiting the decision record.
- The absent per-model-family class default is a gap left open by ADR-0048 rather than a decision
  this change makes; it is stated in the proposal and the pull request.

## Repository-level ADRs created

None.
