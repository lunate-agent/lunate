# ADR Review Manifest

- Status: completed
- Review date: 2026-12-18

## Review Summary

ADR review completed for this change.

## In-Force ADRs Reviewed

The in-force ADR set under `adr/` was reviewed for this change, in particular:

- ADR-0002 (layering and MEAI model types)
- ADR-0016 (workspace boundary and canonical paths)
- ADR-0041 (.NET 11 target, single target framework)
- ADR-0047 (semantic index warm-up, caps, commands and no-watcher decision — superseded by ADR-0049)
- ADR-0048 (prompt overlays, unchanged)

## New Durable ADRs Created

- `adr/0049-semantic-search-watcher-structure-sqlite.md` — records the file watcher,
  structure-aware code chunking, SQLite cache store and restated index lifecycle decisions; status
  accepted, supersedes ADR-0047.
