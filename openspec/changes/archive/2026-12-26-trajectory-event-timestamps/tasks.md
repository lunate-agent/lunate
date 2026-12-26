# Tasks

## 1. Tests first

- [x] 1.1 Add agent-event tests that the channel stamps every emitted event with a UTC timestamp,
      keeps a backwards clock step from moving an event earlier, and that the union/serializer
      exposes and formats `timestamp`.
- [x] 1.2 Add print-mode trajectory tests: every line (including a startup warning) has a
      parseable ISO-8601 UTC timestamp in non-decreasing order, tool-call start/end timestamps are
      present and ordered with a computable duration, and trajectory timestamps agree with the
      session record's timestamps within a small tolerance.
- [x] 1.3 Add agent-loop tests that `ToolCallEnd` follows the tool body's progress event and
      precedes `ToolCallResult` for serial, nested, batched and refused/cancelled paths, and that a
      tool's end timestamp follows its execution on an injected clock.
- [x] 1.4 Add remote-projection/schema tests that the wire notification carries the same timestamp
      as the `--json` line and the published schema includes `timestamp`.

## 2. Implementation

- [x] 2.1 Add `Timestamp` to `AgentEventBase` and the `AgentEvent` union, stamp it centrally in
      `AgentEventChannel` from a `TimeProvider` (UTC, clamped non-decreasing), and serialize it in
      `RemoteEventJson` in the session `"O"` UTC format; stamp the startup warning line too.
- [x] 2.2 Thread one clock through print mode: startup warnings, session create/load via
      `HarnessFactory`, and harness options use the same `TimeProvider`.
- [x] 2.3 Move `ToolCallEnd` after tool execution and before `ToolCallResult` on serial, nested,
      parallel-batch, cancellation and synthetic result paths while keeping call-order determinism.
- [x] 2.4 Update `PublicAPI.Unshipped.txt` (contract and forwarded agent entries), the remote JSON
      schema, conformance samples and any exact-line test expectations.

## 3. Docs, verification and archive

- [x] 3.1 Update `docs/json-events.md`, `docs/extensions-remote.md`,
      `docs/extensions/contributions/event-stream.md` and `docs/dev/spec/extensibility.md` for the
      timestamp field and the tool call end timing.
- [x] 3.2 Run the touched test classes, `dotnet csharpier format .`, a Release build and
      `openspec validate trajectory-event-timestamps --type change --strict`.
- [x] 3.3 Write `changes/<pr>.md`, verify every touched spec requirement/scenario, and archive the
      change as the last commit.
