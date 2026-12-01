# ADR Review Manifest

- Status: completed
- Review date: 2026-12-01

## Review Summary

ADR review completed for this change. The decision is a harness probe's failure signature: which
product line makes an on arm's binding check fail. No new long-term architectural commitment is
established.

## In-Force ADRs Reviewed

- `adr/0027-provider-store-model-profiles-and-usages.md` — the refusal is the product's own usage
  resolution failing; the probe only reports it.
- `adr/0029-provider-api-families.md` — unchanged; a missing family URL is one reason the refusal
  names.
- `adr/0041-net11-target-frameworks.md` — no target-framework or dependency change.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no contract or
  decision-model change.

## New Durable ADRs Created

- None - the change follows the product's `#1082` refusal (itself specified in the `semantic-search`
  and `print-mode` specs) and only moves a harness probe's recognition from a removed warning to that
  refusal.
