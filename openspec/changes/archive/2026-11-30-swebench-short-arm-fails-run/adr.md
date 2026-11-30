# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change. No durable architectural commitment is introduced: the change
is confined to the SWE-bench orchestrator's counting and exit status, so no repository-level ADR was
created.

## In-Force ADRs Reviewed

- ADR-0001 (single-file budgets), ADR-0002 (layering and Microsoft.Extensions.AI model types),
  ADR-0003 (the agent loop runs tools), ADR-0013 (agent loop), ADR-0015/0018 (session format),
  ADR-0041 (.NET 11 target), ADR-0042/0043 (contract closed sets and unions), ADR-0044/0045
  (decision model ownership and package), ADR-0046 (web search layers). None of them constrains how
  `scripts/eval/` counts a benchmark arm or reports a failed run.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
