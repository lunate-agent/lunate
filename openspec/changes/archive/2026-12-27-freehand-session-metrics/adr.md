# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change. The change is a tactical harness fix inside
`scripts/eval/` that reads an external baseline arm's own session files into its existing row
fields and keeps the shared no-session and signal-kill classifications. It changes no dependency,
layer boundary, protocol, tool contract or product behaviour, so no repository-level ADR was
created.

## In-Force ADRs Reviewed

- `adr/0002-layering-and-meai-model-types.md` — no project graph or model type change.
- `adr/0011-repo-quality-tooling.md` — follows existing formatting and test tooling.
- `adr/0037-ci-gate-sized-by-event.md` — no CI gate change.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no contract or product
  model change.
- `adr/0048-prompt-overlays.md` — no prompt or arm configuration change.

None of the in-force ADRs constrains how the SWE-bench harness reads a FreeHand session's meta
and stderr log into an instance row or classifies a zero-turn FreeHand session.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
