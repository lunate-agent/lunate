# ADR Review Manifest

- Status: completed
- Review date: 2026-12-14

## Review Summary

ADR review completed for this change: `refuse-unparseable-wizard-family` makes the setup wizard's
model check refuse a staged API family that does not parse, by name and before a client is built,
instead of deriving the OpenAI-chat adapter from the family enum's zero value. Existing
configuration, session and profile formats are untouched, and no public type changes.

## In-Force ADRs Reviewed

- `adr/0029-provider-api-families.md` — decision 2 says the model carries the family and the family
  selects the adapter (profile override, discovery metadata, catalog entry, then the provider's only
  family). Refusing a family that does not parse is that rule holding: with no family there is no
  adapter to select, and the provider's-only-family fallback is for a preset, never for a custom
  entry whose kind *is* the adapter. This change adds no fallback and no new precedence.
- `adr/0027-provider-store-model-profiles-and-usages.md` — the user-scoped provider store and its
  load-time validation are unchanged; the wizard still writes the same entries and the check still
  runs over the entry the commit will store.
- `adr/0022-model-catalog-and-provider-auth.md` — the generated catalog's `apiFamily` annotation and
  the provider-key auth path are unchanged; the check keeps resolving its credential the same way.
- `adr/0030-native-decisions.md` — the native `systemone` decision profile names its family itself
  and is unaffected, so the decision-only family is still never sent through a chat client.
- `adr/0002-layering-and-meai-model-types.md` — the change stays inside `Lunate.Coding`'s setup
  code and the existing `IChatClientFactory` seam; no project reference, model type or layer moves.
- `adr/0011-repo-quality-tooling.md` — the change is covered by a unit test in the existing
  `tests/Lunate.Coding.Tests` project and adds no tool, script or package.

## New Durable ADRs Created

- None - no major durable architectural decision was introduced. The change restores the behaviour
  ADR-0029 already decided (the family selects the adapter) in one internal helper; it establishes
  no pattern, boundary, technology or contract later changes would cite, and the rule is recorded in
  `openspec/specs/setup-wizard/spec.md`.
