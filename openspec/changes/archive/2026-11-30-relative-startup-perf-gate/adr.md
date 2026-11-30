# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change. The change is a CI measurement decision, not an architecture
change to the product; it amends ADR 0005 through a new addendum rather than editing the accepted
record, and leaves the loop, tool contracts, protocols and dependencies untouched.

## In-Force ADRs Reviewed

- ADR 0005 — startup budgets calibrated from measured baselines (the absolute budgets stay, as report).
- ADR 0005 (addendum, 2026-10-25) — the startup gate reads the floor, not the median (in force; its
  rejected "baseline binary measured in the same job" alternative is taken up).
- ADR 0008 — the release build shape (single file, ReadyToRun, no compression) both measured binaries use.
- ADR 0009 — memory budgets (untouched; the perf job measures startup only).
- ADR 0037 — the CI gate is sized by the event; the dedicated perf leg runs on a push to `main` and the
  nightly, which this change does not move.

## New Durable ADRs Created

- `adr/0005-addendum-relative-startup-gate.md` — the startup gate compares the head with the previous
  release measured beside it, and the absolute budget becomes information on that leg.
