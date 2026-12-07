# ADR Review Manifest

- Status: completed
- Review date: 2026-12-02

## Review Summary

ADR review completed for this change. One durable decision was introduced and recorded as a new
repository-level ADR: the semantic index's lifecycle (warm in the background at session start,
progressive availability with reported progress, a silent retry after a failed warm-up, a
user-scoped code chunk cap and command-line inspect/clear). It reverses the archived
`semantic-search` design's "never at startup" decision, so it is carried here rather than edited
into that record.

## In-Force ADRs Reviewed

- `adr/0003-loop-own-vs-maf-harness.md` — the tool loop runs in `Lunate.Agent`; this change adds no
  loop or tool-contract behaviour.
- `adr/0027-provider-store-model-profiles-and-usages.md` — `usages.embeddings` is the consumer's
  binding; unchanged, and the commands deliberately do not resolve it.
- `adr/0041-net11-target-frameworks.md` — no target-framework change.
- `adr/0043-contract-unions.md` — no contract type changes.
- `adr/0044-decision-model-ownership.md`, `adr/0045-decision-model-package.md` — no decision-model
  change.
- `adr/0046-web-search-layers.md` — the precedent for a user-scoped tool setting beside a tool
  (`tools.webSearch`), which `tools.semanticSearch.maxChunks` follows.

## ADR Files Created

- `adr/0047-semantic-index-warm-at-session-start.md` — the index warms at session start, reports
  progress instead of blocking a search, retries silently after a failed warm-up, takes its code
  chunk cap from a setting and is inspectable/clearable from the command line.

## Superseded or Amended ADRs

None. No in-force ADR is superseded or amended; the reversed decision lived in an archived OpenSpec
change's `design.md`, which is a record and stays as written.
