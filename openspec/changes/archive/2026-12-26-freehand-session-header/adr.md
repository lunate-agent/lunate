# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change. The change is a tactical harness fix for one external
baseline arm in `scripts/eval/`: it injects a run-derived request header into the staged FreeHand
runtime copy and classifies a provider session-header rejection as infrastructure. No dependency,
layer boundary, protocol, tool contract or product behaviour changes, so no repository-level ADR
was created.

## In-Force ADRs Reviewed

- `adr/0041-net11-target-frameworks.md` — no product target or build change.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no contract or product
  model change.
- `adr/0048-prompt-overlays.md` — no prompt or arm configuration change beyond the harness header.

None constrains how the SWE-bench harness stages an external baseline's runtime or classifies its
provider failure.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
