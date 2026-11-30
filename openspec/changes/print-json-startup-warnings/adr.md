# ADR review — print-json-startup-warnings

ADR review completed for this change. No major durable architectural decision was introduced, so no
repository-level ADR file was created.

## In-force ADR context reviewed

- [ADR-0043](../adr/0043-contract-unions.md) — `AgentEvent`/`ExtensionEvent` are C# 15 unions and
  adding a case is a contract change that moves the extension API version. This change keeps the
  startup warning out of the union (the line is a print-mode notice with no run id), so the case set,
  the wire projection and `ExtensionApi.Current` are unchanged.
- [ADR-0040](../adr/0040-hook-based-extensibility-on-observables.md) — the `--json` stream and the
  extension wire are one event projection; the new `warning` line is not an event and is not carried
  on the wire, so the projection is untouched.
- [ADR-0003](../adr/0003-single-loop-tool-execution.md) — the loop stays the only place tools run;
  the change only decides *at composition* whether a requested tool can be offered, before the loop.
- [ADR-0027](../adr/0027-usage-roles.md) and its amendments — the `embeddings` usage role; the
  requirement it declares is still enforced at resolution, and only the failure's presentation
  changes.

## Decisions that did not meet the ADR bar

- The `{"type":"warning"}` startup line in the `--json` stream. It is a frontend output detail: it
  creates no contract kind, no extension surface and no new boundary, and it can be changed or
  removed without touching another repository decision.
- Refusing an explicitly requested optional tool at startup instead of warning beside the run. This is
  the behaviour the semantic-search and print-mode specs now state; it changes no architecture, only
  which code path reports the existing resolution failure.
