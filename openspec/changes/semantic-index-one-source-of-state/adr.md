# ADR Review Manifest

- Status: completed
- Review date: 2026-12-09

## Review Summary

The change is a correctness fix inside `Lunate.Coding`: the semantic index's cache key becomes the
canonical workspace root, and the warm-up it starts becomes observable to the session that started
it. It introduces no new pattern, dependency, boundary or contract, so no repository-level ADR is
written. The in-force ADRs below were read and constrain the design; none is superseded or
revisited.

## In-Force ADRs Reviewed

- `adr/0002-layering-and-meai-model-types.md` — the change stays inside `Lunate.Coding` and adds no
  model or message type.
- `adr/0016-workspace-boundary.md` — the canonical workspace path (symlinks resolved) is the
  boundary's rule, and the cache key now uses the same rule rather than a second one.
- `adr/0027-provider-store-model-profiles-and-usages.md` — untouched: the embeddings usage and the
  profile binding are not changed.
- `adr/0037-ci-gate-sized-by-event.md` — untouched: the CI matrix and its retries stay as they are;
  the reds repeated at attempt two, so this is not a flake to retry.
- `adr/0041-net11-target-frameworks.md` — untouched: no target-framework change.
- `adr/0043-contract-unions.md` (supersedes ADR-0042) — untouched: no contract type is added or
  changed.
- `adr/0045-decision-model-package.md` (amends ADR-0044) — untouched: no decision-model type is
  added or changed.
- `adr/0047-semantic-index-warm-at-session-start.md` — the governing decision. The warm-up still
  starts once at session start, composition still does not wait for it, and a search still does not
  wait for it; this change only makes the existing warm-up observable and the existing cache key
  canonical.

All other files under `adr/` were read for the supersession graph: `0042` is the only superseded
ADR, `0044` is amended by `0045`, and the remaining records concern areas this change does not
touch (release, TUI, protocols, extensions, packages, container execution, media).

## New Durable ADRs Created

- None — no major durable architectural decisions were introduced. The design's D4 records why.
