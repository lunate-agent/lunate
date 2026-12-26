# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change: it extends the SWE-bench eval harness's infrastructure
classification to a container killed mid-run by a signal, reusing the no-session summary/gate
work from #1205. No product code, dependency, layer boundary, contract or loop behaviour changes.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — the print-overlay gate rule is unchanged; the gate already
  refuses a set holding an infrastructure failure, which now includes a signal-killed row.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no product contract,
  event or package changes.
- `adr/0003-loop-own-vs-maf-harness.md` — the product loop is untouched.
- `adr/0041-net11-target-trameworks.md` — no .NET project or target changes.

## New Durable ADRs Created

- None — the change is a tactical harness classification inside the `benchmark-harness` contract.
