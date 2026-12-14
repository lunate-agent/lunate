# ADR Review Manifest

- Status: completed
- Review date: 2026-12-14

## Review Summary

No new durable ADR is created. The change applies the shape decision already measured in ADR-0042 and
used in ADR-0043 to two sets the Mermaid renderer already declares as complete: the public result base
becomes `closed`, and the internal sequence statement base becomes a union. It changes neither the
library boundary nor the host contract; it makes the existing contract compiler-enforced.

## In-Force ADRs Reviewed

- `adr/0039-mermaid-terminal-library.md` — decision 2 already defines the public boundary as "either
  the rendered lines ... or the fallback result", and decision 4 keeps the painting in the TUI. The
  change makes that two-alternative set a `closed` type and keeps the TUI adapter. No package,
  dependency, release or ownership decision moves.
- `adr/0042-contract-closed-sets.md` — its measured comparison is the reason this result is `closed`
  rather than a union: the base carries real properties and a shipped public class shape, and
  PublicApiAnalyzers reports the same entries for a closed type as for the abstract class it
  replaces. The ADR itself is superseded by ADR-0043 only for the contract's sets; its measurements
  and its shape rule for a base that carries state still apply here.
- `adr/0043-contract-unions.md` — its union rule ("cases are otherwise unrelated types with no shared
  base and no state on the base") is the reason `SequenceStatement` becomes a union. The internal set
  has no state or behaviour on its base, so the wrapper changes no authoring surface and no wire.
- `adr/0041-net11-target-frameworks.md` — both `closed` and `union` need `net11.0`, which every
  project already targets; no target framework or publish shape changes.

## New Durable ADRs Created

- None. The shapes are not new decisions; they are the existing rule applied to an internal set and
  to a public result base whose alternatives ADR-0039 already fixed. No later change would cite a new
  ADR for this, and the delta spec and the C# 15 inventory carry the rule.
