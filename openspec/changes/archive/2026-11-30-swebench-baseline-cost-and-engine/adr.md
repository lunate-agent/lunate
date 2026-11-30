# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change. No durable architectural commitment is introduced: the change
picks the provider alias, credential and container-engine variable for one external harness arm in
`scripts/eval/`, so no repository-level ADR was created.

## In-Force ADRs Reviewed

- ADR-0001 (single-file budgets), ADR-0002 (layering and Microsoft.Extensions.AI model types),
  ADR-0003 (the agent loop runs tools), ADR-0013 (agent loop), ADR-0015/0018 (session format),
  ADR-0041 (.NET 11 target), ADR-0042/0043 (contract closed sets and unions), ADR-0044/0045
  (decision model ownership and package), ADR-0046 (web search layers). None of them constrains how
  `scripts/eval/` prices a SWE-bench baseline arm or which container CLI mini-swe-agent drives.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
