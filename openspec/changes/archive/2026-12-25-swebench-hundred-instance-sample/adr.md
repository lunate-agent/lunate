# ADR Review Manifest

- Status: completed
- Review date: 2026-12-22

## Review Summary

ADR review completed for this change: it enlarges the pinned SWE-bench sample and adds McNemar's
paired test to the existing ADR-0048 gate report; the gate decision itself is unchanged.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — decision 6's paired gate threshold and wording are unchanged; the
  report gains the McNemar statistic beside the gate line.
- `adr/0043-contract-unions.md` — no product contract or event type changes.
- `adr/0041-net11-target-frameworks.md` — no .NET project or target changes.

## New Durable ADRs Created

None — the change is an eval-harness measurement update inside the `benchmark-harness` contract.
