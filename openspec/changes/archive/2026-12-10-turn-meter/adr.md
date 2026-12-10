# ADR Review Manifest

- Status: completed
- Review date: 2026-12-10

## Review Summary

ADR review completed for this change; the full `adr/` folder was read and ADR-0048's decision 2 and
decision 7 were followed to the letters they settle here. The change implements the meter ADR-0048
names as one of the three cards waiting on it, adds no dependency and no new architectural
commitment: it carries a display value from a host callback and one transient request message.

The one record change is a correction inside an accepted ADR, not a new ADR: ADR-0048's Context
sentence says the prompt "including the `AGENTS.md` chain and the project notes" stays under 1,000
tokens, which contradicts the record's own decision 7. This change rewrites that sentence in decision
7's words and says so in the pull request, as the card requires. ADR-0048 stays accepted and
immutable elsewhere; a correction that makes a record agree with itself is not a supersession.

## In-Force ADRs Reviewed

- `adr/0048-prompt-overlays.md` — decision 2 (a layer may set whether the meter runs) and decision 7
  (the budget covers Lunate's own text) are the two clauses this change implements and corrects. The
  overlay table's order follows decision 1 and decision 4.
- `adr/0043-contract-unions.md` — `AgentEvent` gains no case; the host is fed through a display
  callback, not the closed union.
- `adr-0002-layering-and-meai-model-types.md` — the meter is a plain string appended to a
  `ChatMessage`; no parallel message type, no upward reference.
- `adr-0015-session-format.md` — the meter is not persisted, so no session-format change and no
  golden-file move.
- `adr-0003-loop-own-vs-maf-harness.md` — the loop keeps its own request assembly; the meter joins it
  where the loop already builds the request.
- `adr-0010-addendum-prompt-caching.md` and `adr-0047-semantic-index-warm-at-session-start.md` — the
  prefix stays byte-identical between steps; the meter appends, never rewrites.

## New Durable ADRs Created

- None. The correction lives in ADR-0048, as the card directs.
