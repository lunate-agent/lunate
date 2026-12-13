# ADR review — eval-build-provenance

ADR review completed for this change. No major durable architectural decision was introduced, and no
repository-level ADR file was created.

The change adds evidence and a report column to the existing eval harness: a `--version` probe in the
instance script, one `lunateVersion` field per instance record, an `expectedHead` on the run, and a
`Build` column in the rendered summary. It introduces no pattern, technology, boundary or contract
that outlives it: no `src/` type, no package, no settings key, no protocol, no dependency edge.

In-force ADRs reviewed as context:

- ADR-0041 (net11 target frameworks) — no target framework is touched.
- ADR-0043 (contract unions) and ADR-0045 (decision model package) — the change adds no contract
  type and no event; the fields live in the eval harness's JSON run record, not the product contract.
- ADR-0048 (prompt overlays) — the report already reads the overlay arms; the build column adds a
  provenance number beside them and pairs nothing new.

`design.md` was skipped: it is conditional, and this change has no cross-cutting pattern, new
dependency, data-model, security, performance or migration concern that needs a design document.
