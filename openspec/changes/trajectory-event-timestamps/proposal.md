## Why

A run's `trajectory.jsonl` is the unmodified `lunate -p --json` event stream, and its events carry no
time at all. Placing a stall or measuring a tool call therefore means cross-referencing the session
record, whose UTC timestamps are a second clock a reader should not have to reconstruct. The same
stream's `tool_call_end` is emitted before the tool body runs, so even with timestamps it could not
give a call's execution duration.

## What Changes

- Every `AgentEvent` gains an optional `Timestamp` stamped centrally by the event channel from the
  run's `TimeProvider`, converted to UTC and clamped so one channel never emits a decreasing time.
  The union exposes it, and the shared event JSON projection writes it as `timestamp` in the same
  ISO-8601 UTC format as session entries, so `--json`/`trajectory.jsonl` and the remote extension
  wire remain one projection.
- Print mode uses one clock for the startup `warning` line, session creation/loading and the harness,
  and the warning line carries the same `timestamp` field, so every trajectory line has a parseable
  UTC timestamp on the session record's clock and the lines are non-decreasing.
- `ToolCallEnd` moves to after the tool body has executed (or been refused, missed, or cancelled) and
  before `ToolCallResult`, on serial, nested, batched and synthetic paths, so a call's start and end
  timestamps bracket its execution and its duration is a subtraction from the trajectory alone.
- Update the affected specs, JSON/remote event documentation, JSON schema and `PublicAPI.Unshipped.txt`
  entries.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-events`: events carry a centrally stamped UTC `Timestamp` that the union exposes and the
  JSON projection serializes; the stamped state on `AgentEventBase` grows by one additive field.
- `agent-loop`: `ToolCallEnd` is emitted after tool execution and before `ToolCallResult` in the
  serial, nested and parallel-batch paths.
- `print-mode`: every `--json` line, including the startup warning, carries an ISO-8601 UTC
  `timestamp` in non-decreasing order; trajectory timestamps agree with the session record's clock;
  tool call start/end timestamps bracket execution.
- `extensions`: the remote `event/<kind>` projection carries the same `timestamp` field `--json`
  writes.

## Impact

- `src/Lunate.Contracts/Events/AgentEvent.cs`, `src/Lunate.Contracts/PublicAPI.Unshipped.txt` and
  `src/Lunate.Agent/PublicAPI.Unshipped.txt` — additive `Timestamp` property on the event base and
  union.
- `src/Lunate.Agent/Loop/AgentEventChannel.cs`, `AgentHarness.cs`, `AgentHarness.Tools.cs`,
  `AgentHarness.ParallelTools.cs` — central timestamp stamping and `ToolCallEnd` after execution.
- `src/Lunate.Coding/Print/` — shared clock for warning/session/harness, timestamped warning line,
  and session create/load through `HarnessFactory` and `PrintMode`.
- `src/Lunate.Extensibility.Remote/Wire/RemoteEventJson.cs`,
  `src/Lunate.Extensibility.Testing/Remote/` and `schemas/extensions-remote.schema.json` — shared
  timestamp projection and schema.
- Docs: `docs/json-events.md`, `docs/extensions-remote.md`, `docs/extensions/contributions/event-stream.md`,
  `docs/dev/spec/extensibility.md`.
- Tests and fixtures for event serialization, print-mode trajectories, agent loop ordering and remote
  event conformance. No new package, no session-format change and no golden session file update.
