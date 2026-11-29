# ADR Review Manifest

- Status: completed
- Review date: 2026-11-29

## Review Summary

The change touches one product file — the Markdown chunking inside `SemanticIndex`, which is
internal, changes no public type and no contract — plus evaluation data and a script under
`scripts/eval/`. It introduces no architecture decision: no loop, tool-contract, protocol or
dependency change, and no new package. The chunking rule (a Markdown section is one chunk; Markdown
has its own chunk budget) is recorded in the `semantic-search` delta and design.md, where the
behaviour belongs, not as a repository-level ADR.

## In-Force ADRs Reviewed

- `adr/0003-loop-own-vs-maf-harness.md` — the loop runs tools, which is why a `semantic_search`
  call is a `tool_call_start` event the summary counts and not a step.
- `adr/0012-tool-contract.md` — the tool's arguments, result and risk are untouched.
- `adr/0015-session-format.md` — no session is written by the harness in a way that changes the
  format; golden files are untouched.
- `adr/0027-provider-store-model-profiles-and-usages.md` — `usages.embeddings` is the role the on
  arms bind in their prepared home; the harness reuses it unchanged.
- `adr/0041-net11-target-frameworks.md` — no target framework moves.
- `adr/0043-contract-unions.md` — the closed `AgentEvent` set is unchanged; the harness reads only
  documented kinds (`usage_updated`, `tool_call_start`, `run_finished`).

## New Durable ADRs Created

- None — no major durable architectural decision was introduced.
