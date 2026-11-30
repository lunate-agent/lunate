# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change. The decisions are harness data and test boundaries: deriving
preset family URLs, carrying a user model catalog in a prepared home, and probing the existing product
warning before sample spend. They do not establish a new long-term architectural commitment.

## In-Force ADRs Reviewed

- `adr/0022-model-catalog-and-provider-auth.md` — the embedded catalog is a generated models.dev snapshot, which is why the OpenRouter embedding model is carried as a home-local user catalog rather than added to the snapshot.
- `adr/0027-provider-store-model-profiles-and-usages.md` — the prepared home uses the normal provider, profile and usage resolution.
- `adr/0029-provider-api-families.md` — the default family's URL is part of the provider entry, so the home derives it from the preset.
- `adr/0041-net11-target-frameworks.md` — no target-framework or dependency change.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no contract or decision-model change.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
