# ADR Review Manifest

- Status: completed
- Review date: 2026-12-02

## Review Summary

ADR review completed for this change. The change adds a fourth benchmark arm to the doc-search eval
harness and turns its hint validation into a rule about the locator a hint names. It does not change
the tool loop, a tool contract, a protocol, a dependency or any product behaviour that an in-force
ADR governs.

## In-Force ADRs Reviewed

- ADR-0003 — the tool loop is Lunate's; the harness only runs the product and reads its events, and
  this change runs one more configuration of it.
- ADR-0041 — net11.0 single target; no project, target or package change.
- ADR-0045 — the decision model's ownership; not touched by a benchmark arm definition.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
