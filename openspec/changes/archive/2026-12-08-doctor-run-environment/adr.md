# ADR Review Manifest

- Status: completed
- Review date: 2026-12-08

## Review Summary

ADR review completed for this change. The full `adr/` folder was read and its supersession links
were followed. The change extends the existing `lunate doctor` report with facts resolved by
existing types — `BashGuard`, `LunateHome`, `OptionalTools` — and adds no long-term architectural
commitment, no dependency and no public contract, so no repository-level ADR is created.

## In-Force ADRs Reviewed

- `adr/0002-layering-and-meai-model-types.md` — the change stays in `Lunate.Coding` and reuses the
  existing model and tool types.
- `adr/0022-model-catalog-and-provider-auth.md` — the credential fact keeps its present/absent shape.
- `adr/0024-bash-guard.md` — the guard's mechanism, probe and notice are reported, and its notice
  stays the one string the tool prints; the guard itself is unchanged.
- `adr/0035-tool-environment-pass-through.md` and
  `adr/0036-tool-child-credential-shape-strip.md` — the report names tool names and a credential's
  presence, never a credential value.
- `adr/0041-net11-target-frameworks.md` — the command keeps targeting `net11.0`.
- `adr/0043-contract-unions.md` — no contract type gains a case; the report is internal.
- `adr/0047-semantic-index-warm-at-session-start.md` — doctor does not warm or enumerate the index;
  it names the tool the settings enable.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
