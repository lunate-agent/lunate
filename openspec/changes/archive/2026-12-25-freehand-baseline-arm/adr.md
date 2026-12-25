# ADR Review Manifest

- Status: completed
- Review date: 2026-12-23

## Review Summary

ADR review completed for this change. No durable architectural commitment is introduced: the
change adds one external SWE-bench baseline arm inside `scripts/eval/` and its committed config,
with no product, protocol, loop or package-boundary change.

## In-Force ADRs Reviewed

- ADR-0001 (single-file budgets), ADR-0002 (layering and Microsoft.Extensions.AI model types),
  ADR-0003 (the agent loop runs tools), ADR-0041 (.NET 11 target), ADR-0042/0043 (contract closed
  sets and unions), ADR-0044/0045 (decision model ownership and package), ADR-0048 (prompt
  overlays). None constrains how `scripts/eval/` stages or runs an external baseline arm.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
