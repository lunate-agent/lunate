## Context

The loop currently reads a tool call's arguments in `ReadArguments` (`src/Lunate.Agent/Loop/AgentHarness.Tools.cs`):
an assembled call serializes its argument dictionary and parses it strictly; an unassembled call reports the
accumulator's failure and keeps the raw `$arguments` fragment only in the event (`AgentHarness.ParallelTools.cs`
mirrors the error for read-only batches). `StreamAccumulator` already stores the failed raw fragment under
`StreamAccumulator.ArgumentsFragmentKey`, but the harness never tries to read it. The benchmark eval derives edit
steps and failed edit steps from the same event stream: `tool_call_start` opens a call, `tool_call_args` names its
arguments and `tool_call_result.isError` closes it.

## Goals / Non-Goals

**Goals:**
- Repair the card's broken shapes from the extracted candidate object and execute the tool when the repaired
  object parses strictly.
- Keep a valid call byte-identical; never invent or rewrite argument values.
- Give a malformed call one retry with the parse error and raw fragment, then a clear failure that remains in
  the history and session.
- Keep the event stream honest for the eval: repaired `tool_call_args` carries the repaired JSON, an unrepaired
  call's result is an error result.

**Non-Goals:**
- Reconstructing missing braces, missing keys or missing values, or guessing an intent for a repair that cannot
  parse.
- An extra model request inside tool execution; the retry is the model's next turn after the error result.
- A public event or contract change; no new event kind or field is added.
- Changing `StreamAccumulator`, the session format or the provider pipeline.

## Decisions

**Repair on the extracted candidate object.** A small internal parser finds the first balanced `{…}` object
from the raw fragment (respecting the string quote style) and normalizes only syntax inside it: it converts
single-quoted strings to double-quoted JSON strings, escapes raw newlines/control characters inside strings,
drops trailing commas before `}`/`]`, and drops trailing text or prose/fence outside the extracted object. It
never supplies missing structure or re-types values. Alternative: regex replacements over the whole raw text —
rejected because prose or a string value containing a comma/quote would be corrupted; alternative: ask the model
to re-emit the call — rejected because that is the retry stage, not repair.

**One shared read result for serial and parallel paths.** `ReadArguments` returns the JSON to emit, the parsed
element, the parse error, the offending fragment and whether repair succeeded. Both `ExecuteCallAsync` and
`ExecuteReadOnlyBatchAsync` use it, so a repair or failure behaves identically in a parallel read-only batch and
in the serial path. Alternative: repair only the serial path — rejected; the card names both parse sites.

**Retry is the next model response, bounded per malformed call.** The loop keeps a count of retry invitations
issued for malformed calls in the current model response. The next model response consumes those slots: a
malformed call with a slot gets the clear failure (tool name, parse error, offending fragment) rather than a
second invitation; malformed calls without a slot get one invitation with the parse error and raw fragment.
Multiple malformed calls in one response each get their own slot, so the bound is per call, not per loop.
Alternative: a retry budget per run/tool — rejected because it would starve later unrelated calls; alternative:
an in-harness extra model request inside tool execution — rejected because it breaks the loop's one-step-per-model-
call event and step accounting.

**History records both outcomes.** The first error result and the clear failure are normal tool-role
`FunctionResultContent` messages through `AppendHistoryMessage`, which mirrors to the session when attached.
The assistant call is never dropped. A repaired call's `ToolCallArgs` event carries the repaired JSON and its
assistant message in history/session carries the same repaired arguments, so the next request's conversation is
consistent with the result. An unrepaired call keeps the model's own malformed content and its failed result.
Alternative: leave the assistant call carrying the raw `$arguments` fragment — rejected because the next
provider request would show a different call from the one whose result was appended.

**Complete valid `$arguments` fragments remain unassembled.** A raw streaming client that sends a complete valid
JSON object under `$arguments` with no parse exception is not malformed; it keeps the existing unassembled error
so the existing safety rule and its scenario still hold. A malformed fragment (from `StreamAccumulator` or a raw
client) enters the same repair path.

## Risks / Trade-offs

- [A malformed object nested inside a truncated outer object looks like a valid candidate] -> extraction only
  takes the first balanced candidate starting at the first `{`; if it fails to parse, later starts after that
  candidate's end are considered, never nested braces inside it.
- [Repaired argument value changes semantics] -> normalization only changes quotes, escapes and trailing commas;
  a string value keeps its characters (newlines become the JSON escape for the same newline), and numbers,
  keys and ordering are untouched.
- [A model repeatedly re-emits malformed arguments] -> each response's malformed call consumes its own retry
  slot; a second attempt fails clearly instead of inviting another retry, and a later unrelated call still gets
  its own retry.
- [The eval's failed-edit count misreads a repaired edit] -> repaired calls emit repaired `tool_call_args` and a
  non-error result, matching the existing eval success path; the test in this change pins both outcomes.

## Migration Plan

No data migration. Existing sessions and event streams are unaffected; a new run simply repairs or retries
malformed calls. No public API, package, setting or session format changes.

## Open Questions

None. The change stays inside ADR-0003's loop/tool-error contract and ADR-0013's turn semantics, and adds no
durable architectural decision.
