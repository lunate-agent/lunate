# ADR Review Manifest

- Status: completed
- Review date: 2026-12-10

## Review Summary

ADR review completed for this change. No durable architectural commitment is introduced: the change
is confined to the SWE-bench orchestrator, adapter and run definition, which report a provider's
billing/auth wall and refuse to spend below a stated balance. No product boundary, loop, tool
contract, protocol or dependency changes, so no repository-level ADR was created.

## In-Force ADRs Reviewed

- ADR-0001 (single-file budgets), ADR-0002 (layering and Microsoft.Extensions.AI model types),
  ADR-0003 (the agent loop runs tools), ADR-0013 (agent loop), ADR-0015/0018 (session format),
  ADR-0041 (.NET 11 target), ADR-0042/0043 (contract closed sets and unions), ADR-0044/0045
  (decision model ownership and package), ADR-0046 (web search layers), ADR-0048 (prompt overlays).
  None of them constrains how `scripts/eval/` guards a benchmark run's spend or reports a failed arm.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
