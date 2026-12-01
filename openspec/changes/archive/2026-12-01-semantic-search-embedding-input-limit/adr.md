# ADR Review Manifest

- Status: completed
- Review date: 2026-12-01

## Review Summary

ADR review completed for this change. The design stays inside the existing semantic-search,
model-catalog and provider-adapter architecture: it reads an already-published model fact
(`contextWindow`), records it in the existing cache, and adds a bounded retry/skip path inside the
existing index. No new durable architectural decision was introduced, so no repository-level ADR
was created and no ADR is superseded.

## In-Force ADRs Reviewed

- `adr/0002-layering-and-meai-model-types.md` — the change stays in `Lunate.Coding`, uses the
  existing `IEmbeddingsClient` seam and adds no parallel model type.
- `adr/0003-loop-own-vs-maf-harness.md` — the change does not touch the loop or tool invocation.
- `adr/0012-tool-contract.md` — `semantic_search` keeps its tool contract, schema and risk;
  the skip report is result text.
- `adr/0022-model-catalog-and-provider-auth.md` — the input token limit is read from the model
  catalog's `contextWindow`, not a new credential or provider fact.
- `adr/0027-provider-store-model-profiles-and-usages.md` — the resolved `embeddings` usage and its
  profile `contextWindow` remain the configuration path; no new settings key.
- `adr/0029-provider-api-families.md` — the provider error is read from the existing
  `openai-chat` embeddings wire; no family change.
- `adr/0041-net11-target-frameworks.md` — no multi-targeting or framework change.
- `adr/0042-contract-closed-sets.md`, `adr/0043-contract-unions.md`,
  `adr/0044-decision-model-ownership.md`, `adr/0045-decision-model-package.md` — no contract,
  event, decision-model or package boundary is touched.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
