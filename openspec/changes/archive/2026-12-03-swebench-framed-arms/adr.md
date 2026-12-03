# ADR Review Manifest

- Status: completed
- Review date: 2026-12-03

## Review Summary

ADR review completed for this change. It adds a committed SWE-bench task template, a `framing`
and `tools` field on a benchmark arm, and the adapter flags that apply them. It does not change the
tool loop, a tool contract, a protocol, a dependency or any product behaviour that an in-force ADR
governs: the product's `--tools` flag already exists, and the framing is harness data handed to
Lunate as its prompt.

## In-Force ADRs Reviewed

- ADR-0003 — the tool loop is Lunate's; the harness runs the product as a black box and only reads
  its events, so a benchmark prompt is data, not loop behaviour.
- ADR-0041 — net11.0 single target; no project, target or package change.
- ADR-0045 — the decision model's ownership; not touched by a benchmark arm definition.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
