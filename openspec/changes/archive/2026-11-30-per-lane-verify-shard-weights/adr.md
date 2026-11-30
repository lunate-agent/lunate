# ADR Review Manifest

- Status: completed
- Review date: 2026-12-01

## Review Summary

ADR review completed for this change. It is confined to the gate tooling — `scripts/test-parallel.sh`,
`scripts/shard-weights.sh`, `scripts/gate-tests.sh` and the committed weight table — and to the
`ci-pipeline` requirement that describes the verify shard partition. Recording a wall time per lane
instead of once for every lane is a property of the build tooling: it changes neither the agent loop,
the tool contract, the protocols, the dependencies nor the public API, and it can be replaced by any
other scheduler without touching the product. No repository-level ADR is created.

## In-Force ADRs Reviewed

- `adr/0003-loop-own-vs-maf-harness.md` — the loop is untouched; the shard scheduler only decides which
  test modules a CI leg runs.
- `adr/0005-startup-budget.md` — the startup budget is still measured once, on shard 1, and the
  change's whole point is that the leg which pays it is planned with its own lane's recorded cost.
- `adr/0015-session-format.md` — no session entry, schema version or golden fixture changes.
- `adr/0041-net11-target.md` — no target framework, project or publish shape changes; the change edits
  bash gate scripts and one committed table.
- `adr/0043-contract-unions.md` / `adr/0045-decision-model-package.md` — no contract or package boundary
  is touched, so no public API entry changes.

## New Durable ADRs Created

- None — the shard partition and how it records its weights are CI tooling covered by the
  `ci-pipeline` spec; they are not a durable architectural decision about the product.
