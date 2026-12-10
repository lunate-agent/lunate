# ADR Review Manifest

- Status: completed
- Review date: 2026-12-11

## Review Summary

ADR review completed for this change.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — the decision this change implements: a minimal base plus a class
  overlay, an optional model-family tweak and a mode overlay; a layer may change text, the
  model-facing tool set (narrowing only) and limits; the mode overlay is chosen by the launch mode
  and never by a setting; layers are embedded resources, never fetched; the 1,000-token budget
  covers Lunate's own text, base plus layers. The `-p` mode overlay is one of the three cards it
  names (#1110).
- `adr/0003-loop-own-vs-maf-harness.md` — the loop runs tools, so a withheld tool is a registry
  shape, not a harness special case.
- `adr/0002-tool-contracts.md` family (tool contract, `ToolExposure`) — withholding a tool is
  registering nothing; it does not add an exposure tier.
- `adr/0043-contract-unions.md` — the `AgentEvent`/`ExtensionEvent` sets are untouched: no event is
  added or removed, `TodoUpdated` stays for the frontends that offer the tool.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. The change implements ADR-0048's
  mode layer for `-p`; the composition order, the narrowing-only rule, the launch-mode selection and
  the embedded-resource source are all that ADR's decisions, not new ones.
