# ADR Review Manifest

- Status: completed
- Review date: 2026-12-11

## Review Summary

ADR review completed for this change.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — the decision this change implements: a minimal base plus a class
  overlay, an optional model-family tweak and a mode overlay; a layer may change text, the
  model-facing tool set (narrowing only) and limits; layers are embedded resources, never fetched;
  the 1,000-token budget covers Lunate's own text, base plus layers. Its decision 3 says the mode
  overlay is chosen by the launch mode and never by a setting; the card (#1110, decisions 1–3)
  overrides that for this layer: it merges off and the `printOverlay` row selects it, because
  ADR-0048's "ships" means enabled by default in a release rather than merged, and the selection is
  what the eval and a user need before the post-merge measurement. The launch mode still decides
  that the section may apply, and the withheld tool set stays the mode's own. The `-p` mode overlay
  is one of the three cards the ADR names (#1110). Decision 5's layer record is implemented here for
  the layer this card introduces: a print run records its composed layers by name and in order on
  the existing prompt-section entry, while the record's printing without a model call stays the
  `agent-sessions` work the ADR names.
- `adr/0003-loop-own-vs-maf-harness.md` — the loop runs tools, so a withheld tool is a registry
  shape, not a harness special case.
- `adr/0002-tool-contracts.md` family (tool contract, `ToolExposure`) — withholding a tool is
  registering nothing; it does not add an exposure tier.
- `adr/0043-contract-unions.md` — the `AgentEvent`/`ExtensionEvent` sets are untouched: no event is
  added or removed, `TodoUpdated` stays for the frontends that offer the tool.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. The change implements ADR-0048's
  mode layer for `-p`; the composition order, the narrowing-only rule, the embedded-resource source
  and the 1,000-token budget are that ADR's decisions, not new ones. The one deviation — this layer
  merges off and a settings row selects it — is the maintainer's card decision on #1110, recorded in
  the change's design (D5); it is not a new durable architecture and no ADR is amended by hand here.
