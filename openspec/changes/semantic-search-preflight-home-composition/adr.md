# ADR Review Manifest

- Status: completed
- Review date: 2026-12-01

## Review Summary

ADR review completed for this change. The decisions are harness data and probe boundaries: which
launch flags the preflight sessions pass, and how the composed tool list is read. No new long-term
architectural commitment is established.

## In-Force ADRs Reviewed

- `adr/0027-provider-store-model-profiles-and-usages.md` — the probes keep using the prepared home's usage resolution.
- `adr/0029-provider-api-families.md` — unchanged; the binding probe still relies on the entry's family URLs.
- `adr/0041-net11-target-frameworks.md` — no target-framework or dependency change.
- `adr/0043-contract-unions.md` and `adr/0045-decision-model-package.md` — no contract or decision-model change.

## New Durable ADRs Created

- None - the change removes a launch flag from a harness probe; it does not touch the product's tool
  composition or the launch-flag contract.
