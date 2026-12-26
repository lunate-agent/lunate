## Context

`lunate -p --json` writes one `AgentEvent` per line, and the SWE-bench adapter keeps that stdout
unchanged as `trajectory.jsonl`. Today the events carry `type`, `runId`, optional `sessionId`,
`parentRunId`, `source` and kind-specific fields, but no time. The session record beside it stamps
every entry with `DateTimeOffset.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture)` from
the session's `TimeProvider`. The event channel already stamps `SessionId` through `AgentEventBase`
centrally, and `RemoteEventJson` is the single JSON projection shared by `--json` and the remote
extension wire (ADR-0040, ADR-0043).

The loop currently emits `ToolCallStart`, `ToolCallArgs` and `ToolCallEnd` before executing a tool
body, then executes it and emits `ToolCallResult`. That made `ToolCallEnd` the end of argument
emission, not the end of the call, so start/end timestamps could not measure execution.

```mermaid
sequenceDiagram
    participant H as AgentHarness
    participant C as AgentEventChannel
    participant R as RemoteEventJson / PrintEventJson
    participant T as trajectory.jsonl / session
    H->>C: Emit(AgentEvent)
    C->>C: stamp Timestamp from TimeProvider (UTC, non-decreasing)
    C-->>H: stamped AgentEvent
    H->>R: Serialize(AgentEvent)
    R-->>T: one JSON line with timestamp
    Note over T: session entries use the same TimeProvider and "O" UTC stamp
```

Assumption: the consumer of a trajectory is a person or script reading `--json`/`trajectory.jsonl`
directly; no new event kind is needed.

## Goals / Non-Goals

**Goals:**

- Every event of a run carries a UTC timestamp on the same clock as the session record, serialized
  as ISO-8601 UTC (`"O"` format) and non-decreasing within the emitted stream.
- The shared JSON projection keeps `--json`, `trajectory.jsonl` and the remote extension wire one
  object shape, including `timestamp`.
- A tool call's `tool_call_start` and `tool_call_end` bracket its execution so its duration is
  computable from the trajectory alone.

**Non-Goals:**

- No session file schema change, no golden session update, no new package and no change to the
  SWE-bench or doc-search harness scripts.
- No new event kind and no change to ACP's `session/update` projection beyond its existing mapping.
- No timing of model calls as a new event pair; model-call gaps remain visible from consecutive
  event timestamps.

## Decisions

- **Timestamp on `AgentEventBase`, stamped by the channel.** `AgentEventBase` gains an optional
  `DateTimeOffset? Timestamp { get; init; }` and the `AgentEvent` union exposes `Timestamp` beside
  `SessionId`, `ParentRunId` and `Source`. `AgentEventChannel.Emit` stamps every emitted event from
  its `TimeProvider` (default `TimeProvider.System`), converts it to UTC and clamps it to the last
  timestamp the channel emitted, guarded by a lock, so a backwards clock jump or replayed buffered
  body events cannot put a later line earlier. Keeping the field on the event rather than computing
  it in `PrintEventJson` lets `RemoteEventJson` stay the one projection for `--json` and the wire,
  and lets in-process observers see when an event occurred. Existing manually constructed events and
  serialization tests keep a null timestamp so the serializer omits it; every event emitted by a run
  is stamped. Alternative: compute the timestamp only while print mode serializes. Rejected because
  the wire and `--json` would then diverge, breaking the one-projection rule.
- **Same clock as the session record.** Print mode resolves one `TimeProvider` (`PrintModeOptions`
  or `TimeProvider.System`) and uses it for `PrintStartupWarnings`, the harness options, and session
  creation/loading through `HarnessFactory.CreateSession` and `Session.Load`. `Session` already
  stamps entries from its provider, so production reads the system UTC clock in both places and a
  test can inject one controllable clock to prove the two never drift. Alternative: leave sessions on
  `TimeProvider.System` and rely on wall-clock proximity. Rejected because injected clocks would
  disagree and the acceptance test could not pin the shared clock.
- **ISO-8601 UTC format and field placement.** `RemoteEventJson.Serialize` writes `timestamp` after
  `runId` using `timestamp.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture)`, the exact
  format and invariant culture of `SessionFormat.Serialize.Stamp`, producing
  `2026-10-06T12:00:00.0000000+00:00`. It parses as ISO-8601 UTC with zero offset and compares
  directly with session stamps without a conversion. The startup `warning` line also carries
  `timestamp`, stamped from the same print-mode clock, so every line of a trajectory has one.
  Alternative: `Z` suffix via `UtcDateTime.ToString("O")`. Rejected because the session record uses
  the `DateTimeOffset` `"O"` form and matching it byte-for-byte avoids any perceived drift.
- **`ToolCallEnd` marks the end of execution.** In `ExecuteCallAsync` and `RunNestedToolAsync`, emit
  `ToolCallStart` and `ToolCallArgs` before the body, then `ToolCallEnd` after the body returns (or
  the call is denied, unknown, malformed or cancelled) and before `ToolCallResult`. In
  `ExecuteReadOnlyBatchAsync`, keep `ToolCallStart`/`ToolCallArgs` in call order before the bodies,
  then emit `ToolCallEnd` and `ToolCallResult` in the same call order after the bodies complete so
  the stream stays deterministic; buffered body events replay before that call's end. Synthetic
  result paths emit `ToolCallEnd` before their `ToolCallResult`. This is a spec delta against the
  old turn-semantics wording (end before execution) because the card requires the call's duration to
  be a subtraction. Alternative: keep the old order and let readers subtract
  `tool_call_start` from `tool_call_result`. Rejected because the card names the start and end
  events and a start-to-end span that excludes execution would be near zero.
- **Contract/version handling.** Adding a property to the public event contract is additive:
  `PublicAPI.Unshipped.txt` gains `AgentEventBase.Timestamp` and `AgentEvent.Timestamp` (and the
  forwarded entries in `Lunate.Agent`). No event kind is added, so `ExtensionApi.Current` stays at
  `1.19.0` and no new extension-author version note is required; this follows the additive
  `ToolContext.ReadWindowLines` precedent. ADR-0043's stamped-state list grows by the timestamp on
  the same base record, which is an extension of that record's role rather than a new architecture
  decision, so no repository-level ADR is created and ADR-0043 stays in force.

## Risks / Trade-offs

- [A progressing wall clock still allows equal timestamps, not strictly increasing ones] -> The
  requirement is non-decreasing, and clamping preserves equality on a coarse clock; durations are
  non-negative.
- [Parallel batch end timestamps all land at replay time after every body] -> The stream stays
  deterministic in call order; a single batched call's span includes its wait for siblings, which
  is documented by the deterministic-order trade-off. Serial and nested calls measure their own
  execution.
- [Extra `timestamp` changes exact JSON line expectations] -> Update the golden projection tests and
  print-mode assertions; events constructed without a timestamp keep their old output because the
  serializer omits null, while run events are always stamped.
- [Moving `ToolCallEnd` changes event order relative to tool progress events] -> Update the loop
  tests and specs; the sequence validator still requires start → args → end → result per call id and
  the event stream remains deterministic.

## Migration Plan

Additive for consumers: the new field is ignored by readers of the JSON stream and extensions that
do not use it, and old manually crafted events still serialize without a timestamp. No session or
stored-data migration. Rollback is reverting the change; no persisted trajectory or session format
dependency is added.

## Open Questions

None. The contract additive property and the `ToolCallEnd` timing decision are carried out inside
the card's explicit acceptance through spec deltas; no in-force ADR needs supersession.
