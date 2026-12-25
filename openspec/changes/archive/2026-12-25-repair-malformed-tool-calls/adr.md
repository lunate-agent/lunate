# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change; the `adr/` folder was read and the in-force set was walked through its
`Supersedes` links. The change repairs and retries malformed tool arguments inside the existing loop and tool
contract; it adds no new dependency, protocol, event kind or public API.

## In-Force ADRs Reviewed

- `adr/0003-loop-own-vs-maf-harness.md` — the loop still owns tool execution and turns tool failures into
  teaching error results; a malformed call is repaired or becomes an error result in the same loop, never a
  thrown exception or a framework-invoked tool.
- `adr/0013-agent-loop.md` — turn semantics and the safety rule (`AgentEvent` sequence, tool calls started and
  completed in order) stay intact; an unrepaired call still produces a `ToolCallResult` and the history message.
- `adr/0002-layering-and-meai-model-types.md` and `adr/0012-tool-contract.md` — the `ITool` contract, tool
  schema and `ToolResult` stay unchanged; arguments are still handed to tools as `JsonElement`.
- `adr/0015-session-format.md` — no session entry kind, schema or golden fixture changes; the existing history
  append path records tool results.
- `adr/0043-contract-unions.md` — the closed event set is unchanged; no event kind or property is added.
- `adr/0048-prompt-overlays.md` — the eval's step and failed-edit counts remain readings of the existing event
  stream (`tool_call_start`/`tool_call_args`/`tool_call_result`).

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. The behaviour change is carried by the
  `agent-loop` spec delta and the card's implementation.
