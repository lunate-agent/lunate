# ADR Review Manifest

- Status: completed
- Review date: 2026-12-14

## Review Summary

ADR review completed for this change. The change applies decisions already in force: ADR-0041 puts
every project on `net11.0` (which makes `closed` and `union` available) and ADR-0043 records the
`union` shape for the contract's closed sets. Closing two more hierarchies and turning two internal
result records into unions does not establish a new durable commitment, so no repository-level ADR
was created and no prior ADR is superseded.

## In-Force ADRs Reviewed

- `adr/0041-net11-target-frameworks.md` — every project targets `net11.0`; C# 15 `closed` and
  `union` compile and run on that target.
- `adr/0043-contract-unions.md` — the contract's closed sets are C# 15 unions over their case
  records; supersedes ADR-0042.
- `adr/0045-decision-model-package.md` — the decision model/engine split; not touched by this
  change, reviewed for dependency direction only.

## New Durable ADRs Created

- None — no major durable architectural decisions were introduced. The choice between `closed` and
  `union` per type is recorded in the change's `design.md`, and it follows ADR-0041 and ADR-0043.
