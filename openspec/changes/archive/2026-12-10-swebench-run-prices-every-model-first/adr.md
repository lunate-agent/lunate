# ADR Review Manifest

- Status: completed
- Review date: 2026-12-11

## Review Summary

ADR review completed for this change.

## In-Force ADRs Reviewed

- `adr/0022-model-catalog-and-provider-auth.md` — the embedded catalog is the product's price source;
  this change reads the same catalog for the eval harness's pre-flight and adds no second catalog.
- `adr/0005-budget-calibration.md` — spend caps are the product's own budget surface; the eval harness
  keeps its one cost cap and only stops reporting an accounting stop as that cap.
- `adr/0017-extensibility-architecture.md` — no dependency boundary moves: the change is confined to
  `scripts/eval/` and its tests.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. The resolution order, the pinned
  price entry and the cap basis are behaviours of the benchmark harness, specified in
  `openspec/specs/benchmark-harness/spec.md` rather than as a repository-wide commitment.
