# ADR Review Manifest

- Status: completed
- Review date: 2026-12-25

## Review Summary

ADR review completed for this change. The sizing formula and shared lookup are implementation
policies inside the existing agent/tool boundaries; they introduce no durable architectural
commitment beyond the card, and ADR-0033's unknown-window rule for skills budgets remains untouched.

## In-Force ADRs Reviewed

- ADR-0003: loop owns tool execution and context admission
- ADR-0012: tool contract and context hygiene (spill pointers, read ledger)
- ADR-0013: agent loop and compaction
- ADR-0033: unknown context window disables skills-index budgets (unchanged; this change uses a
  floor for the two context-hygiene sizes instead)
- ADR-0041: single `net11.0` target
- ADR-0048: prompt overlays and session layer records

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
