# ADR Review Manifest

- Status: completed
- Review date: 2026-12-22

## Review Summary

ADR review completed for this change: it corrects the SWE-bench eval harness's classification of
no-session instances, its summary/gate completeness and its stale-container pre-flight.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — the print-overlay gate's rule is unchanged; this change only makes
  the gate refuse a set that holds an infrastructure failure instead of giving a verdict.
- `adr/0043-contract-unions.md` — no product contract or event type changes.
- `adr/0003-loop-own-vs-maf-harness.md` — the product loop is untouched.
- `adr/0041-net11-target-trameworks.md` — no .NET project or target changes.
- `adr/0045-decision-model-package.md` — package boundaries are untouched.

## New Durable ADRs Created

- None — the change is a harness correction inside the `benchmark-harness` contract.
