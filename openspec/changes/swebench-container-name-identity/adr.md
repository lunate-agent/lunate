# ADR Review Manifest

- Status: completed
- Review date: 2026-12-27

## Review Summary

ADR review completed for this change. It is an eval-harness container-naming fix inside the
Python SWE-bench tooling; it introduces no durable product architectural decision.

## In-Force ADRs Reviewed

- `adr/0041-net11-target-frameworks.md` — no .NET project or target change; Python eval tooling
  only.
- `adr/0043-contract-unions.md` — no product contract, event or hook type changes.
- `adr/0045-decision-model-package.md` — no decision-model or package change.
- `adr/0048-prompt-overlays.md` — no prompt-overlay or paired-gate behaviour change.
- `adr/0049-semantic-search-watcher-structure-sqlite.md` — no semantic-index or watcher change;
  this only guards eval container names and the existing pre-flight reporting path.
- The remaining in-force ADRs govern product code, tools, protocols and CI policy outside this
  change's eval-harness scope and are unaffected.

## New Durable ADRs Created

- None - hashing the arm/model/instance identity into a fixed-width container-name suffix is an
  internal eval-harness detail and does not establish a cross-cutting product commitment.
