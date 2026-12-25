# ADR Review Manifest

- Status: completed
- Review date: 2026-12-25

## Review Summary

ADR review completed for this change. The change is a harness-only extension of the SWE-bench run
definition and prepared-home data; it introduces no durable architectural decision and keeps the
existing product boundary, provider API families and credential rules unchanged.

## In-Force ADRs Reviewed

- `adr/0002-layering-and-meai-model-types.md` — harness stays outside the product layering.
- `adr/0003-loop-own-vs-maf-harness.md` — no change to the product loop.
- `adr/0017-extensibility-architecture.md` — no new extension or public contract.
- `adr/0022-model-catalog-and-provider-auth.md` — local arm reuses the existing catalog and
  credential-resolution path.
- `adr/0027-provider-store-model-profiles-and-usages.md` — no provider-store schema change; the
  prepared home uses a models.json entry instead of a new profile.
- `adr/0029-provider-api-families.md` — local config names the existing `openai-chat` family.
- `adr/0041-net11-target-frameworks.md` — no project or target change.
- `adr/0048-prompt-overlays.md` — no change to the overlay gate or pinned comparison.

## New Durable ADRs Created

- None — no major durable architectural decisions were introduced.
