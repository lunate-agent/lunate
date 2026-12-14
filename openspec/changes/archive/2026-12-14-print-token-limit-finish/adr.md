# ADR Review Manifest

- Status: completed
- Review date: 2026-12-14

## Review Summary

ADR review completed for this change: `print-token-limit-finish`, which makes print mode treat a
`RunFinished(token_limit)` terminal event as a finished run — answer on stdout, a diagnostic naming
the token limit on stderr, exit code 1 — and reserves the "the run ended without a finish event"
diagnostic for a stream that carried no stop reason.

## In-Force ADRs Reviewed

- `adr/0043-contract-unions.md` — the contract's closed sets (`AgentEvent`, `ExtensionEvent`, the seven
  hook-result families) are C# 15 unions, and adding a case is a contract change. The `RunFinished`
  stop reason is a plain string on the record, and this change leaves that shape alone: it neither
  adds nor removes an event case and does not touch `Lunate.Contracts`. The card's proposed stop-reason
  union is left to the maintainer because it would reshape the contract.
- `adr/0003-loop-own-vs-maf-harness.md` (the loop owns tool execution and terminal events) — untouched: the
  harness still emits `RunFinished(token_limit)`, only the print frontend's reading of it changes.
- `adr/0002-layering-and-meai-model-types.md` — `Lunate.Coding` still consumes `Lunate.Agent`; no
  reference direction moves.
- `adr/0041-net11-target-trameworks.md` — no target framework, C# version or publish shape changes.
- `adr/0045-decision-model-package.md` — the decision model and its package boundaries are untouched.
- `adr/0048-prompt-overlays.md` — the print overlay and the four-tool table are untouched.

## New Durable ADRs Created

- None — the change pins one frontend's mapping of an existing, already-documented stop reason inside
  the `print-mode` contract. It establishes no pattern, boundary, technology or contract later changes
  would cite; the rule is written down in `openspec/specs/print-mode/spec.md`.
