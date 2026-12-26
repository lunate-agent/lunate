# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change. No new durable architectural decision is introduced: the
card adds an additive timestamp to the existing centrally stamped event state and moves
`ToolCallEnd` to after execution, both inside the existing loop and event-contract boundaries. The
shared `RemoteEventJson` projection remains the one event projection (ADR-0040), and ADR-0043's
stamped state on `AgentEventBase` grows by one field without changing the union shape or adding a
kind. The tool-call ordering change is a spec-level event sequence update, not a new architecture
commitment. Because the change is additive on the public contract and adds no event kind, no
`ExtensionApi.Current` bump or extension-author version note is needed; `PublicAPI.Unshipped.txt`
records the new members.

## In-Force ADRs Reviewed

- `adr/0003-loop-own-vs-maf-harness.md` — the loop still owns tool execution and emits the tool
  events around it.
- `adr/0012-tool-contract.md` — no tool contract change beyond the additive event timestamp.
- `adr/0013-agent-loop.md` — the loop still streams one ordered event path; `ToolCallEnd` timing is
  updated in the agent-loop spec.
- `adr/0015-session-format.md` — no session format change; the trajectory reuses the session
  record's UTC clock instant without changing the session format.
- `adr/0018-session-schema-2.md` — no schema version change.
- `adr/0040-hook-based-extensibility-on-observables.md` — the remote event wire keeps the same
  single JSON projection as `--json`, now including the timestamp.
- `adr/0041-net11-target-frameworks.md` — no target-framework change.
- `adr/0043-contract-unions.md` — `AgentEventBase` keeps the stamped state; `Timestamp` joins it
  additively and the union exposes it. No new event kind and no union shape change.
- `adr/0045-decision-model-package.md` — no decision-model or package boundary change.
- `adr/0048-prompt-overlays.md` — no print-mode overlay change.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. No repository-level ADR file was
  created.
