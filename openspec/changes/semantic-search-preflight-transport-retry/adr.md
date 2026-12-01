# ADR Review Manifest

- Status: completed
- Review date: 2026-12-01

## Review Summary

ADR review completed for this change. The change retries one preflight probe inside the doc-search
benchmark harness; it does not change the tool loop, a tool contract, a protocol, a dependency or a
product behaviour that an in-force ADR governs.

## In-Force ADRs Reviewed

- ADR-0003 — the tool loop is Lunate's; the harness only runs the product and reads its events.
- ADR-0041 — net11.0 single target; no project or package change.
- ADR-0045 — the decision model's ownership; not touched by a benchmark harness retry.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
