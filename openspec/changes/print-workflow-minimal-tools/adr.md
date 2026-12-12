# ADR Review Manifest

- Status: completed
- Review date: 2026-12-12

## Review Summary

ADR review completed for this change.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — the decision this change implements, on the mode layer it
  introduced. Decision 1 (fixed order: base, class, mode) is untouched. Decision 2 says a layer may
  change the text and the model-facing tool set, narrowing only — the allowlist is exactly that
  narrowing, and the change adds no other kind of effect. Decision 6 (a shipped layer must beat the
  base for its class on a paired measurement, at least 3 more with no more than 1 lost) is the card's
  fourth acceptance check: this change commits the paired arms that produce the verdict and does not
  claim the verdict. Decision 7 (the 1,000-token budget covers the base plus every layer) holds with
  room to spare.
- `adr/0003-loop-own-vs-maf-harness.md` — the loop runs tools, so a withheld tool stays a registry
  shape: nothing is hidden, nothing is refused at call time by the mode. A call to a withheld name is
  the loop's existing teaching unknown-tool result.
- `adr/0002-tool-contracts.md` family (the tool contract, `ToolExposure`, approval risk) — withholding
  a tool is registering nothing; no exposure tier and no risk value changes.
- `adr/0043-contract-unions.md` — no `AgentEvent` or `ExtensionEvent` case is added, removed or
  reused; `TodoUpdated` keeps its place for the interactive session.
- `adr/0041-target-framework.md` — no target changes; the change is text, an allowlist and eval data.

## New Durable ADRs Created

- None — no major durable architectural decision was introduced. The allowlist, the four-step text
  and the doctor report are ADR-0048's mode layer applied, not a new architecture. The one policy
  dimension — the ship gate — is ADR-0048 decision 6 and is the card's own acceptance check, not a
  new decision; it is not amended by hand here.
