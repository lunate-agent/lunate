# ADR Review Manifest

- Status: completed
- Review date: 2026-12-10

## Review Summary

ADR review completed for this change. No durable architectural commitment is introduced: the change
lowers the Python floor of a generated benchmark helper, extends the test that pins it, and adds a
pre-spend preflight mode that executes the collector once per Python version in the sample. The
adapter gains that one mode and the orchestrator one call before its arms; the product layering, the
session format, the public API and the harness's failure reporting are unchanged.

## In-Force ADRs Reviewed

- ADR-0001 (single-file publish budgets), ADR-0002 (layering and Microsoft.Extensions.AI model types),
  ADR-0003 (the agent loop runs tools), ADR-0013 (agent loop), ADR-0015/0018 (session format), ADR-0041
  (.NET 11 target), ADR-0042/0043 (contract closed sets and unions), ADR-0044/0045 (decision model
  ownership and package), ADR-0046 (web search layers). None of them constrains the Python version of a
  script the SWE-bench adapter drops into an instance, how that script's compatibility is checked, or a
  benchmark run's container preflight.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
