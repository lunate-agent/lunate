# ADR Review Manifest

- Status: completed
- Review date: 2026-12-15

## Review Summary

ADR review completed for this change. No major durable architectural decision was introduced: the
change extends an eval harness's definition kinds and reuses the SWE-bench twin's existing
`print_overlay_home_files` helper, so no new repository-level ADR file was created.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — decision 6 requires a paired measurement of a shipped overlay on
  both the doc-search set and a SWE-bench sample, in the overlay's own mode; this change supplies the
  doc-search half's expression of that pair and does not change the decision.
- `adr/0041-net11-target-frameworks.md` — no target framework or package change; the work is Python
  eval tooling only.
- `adr/0047-semantic-index-warm-at-session-start.md` — unchanged; the overlay pair runs with no
  `semantic_search` configuration, exactly the base arm.

## New Durable ADRs Created

- None — no major durable architectural decisions were introduced.
