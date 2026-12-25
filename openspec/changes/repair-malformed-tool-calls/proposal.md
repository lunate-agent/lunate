## Why

A model with a small context or weak instruction following sometimes writes a tool call whose arguments are
*nearly* JSON: prose or a code fence around the object, trailing text after it, single quotes, an unescaped
newline inside a string, or a trailing comma. Today the arguments are parsed strictly, so that reply is dead on
arrival: the tool never runs and the model only gets a generic parse failure. The raw fragment is already kept,
but nothing tries to read it.

## What Changes

- **Repair leniently before the strict parse.** Extract the balanced candidate object from the reply, then
  repair only the syntax around it — prose and code fences, trailing text after the object, single-quoted
  strings, unescaped newlines/control characters inside strings and trailing commas — and parse the repaired
  text strictly. A valid call is untouched: its arguments stay byte-identical.
- **One retry per malformed call.** When repair cannot produce a valid object, the tool does not run and the
  error result carries the parse error and quotes the raw fragment back so the model can correct itself. A
  second malformed attempt at that call fails clearly — naming the tool, the parse error and the offending
  fragment — and the failed tool result stays in the turn's history and session instead of being dropped.
- **The step record stays honest.** A repaired call's `ToolCallArgs` event carries the repaired arguments, its
  history assistant call carries the same repaired arguments, and its `ToolCallResult` succeeds, so the eval
  counts it as a normal successful edit step; an unrepaired call's event carries the offending fragment and an
  error result, so it counts as a failed call.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-loop`: malformed tool arguments are repaired from the extracted candidate object before the strict
  parse; an unrepairable call is retried once through the model and then fails clearly in the history; valid
  calls are untouched and the tool-call events record repaired arguments and failures accurately.

## Impact

- `src/Lunate.Agent/Loop/AgentHarness.Tools.cs` and `src/Lunate.Agent/Loop/AgentHarness.ParallelTools.cs` —
  shared argument read/repair path, retry accounting and failure messages on both serial and read-only batch
  paths.
- A new internal argument repair helper under `src/Lunate.Agent/Loop/`.
- Tests in `tests/Lunate.Agent.Tests/Loop/`.
- Documentation: `docs/dev/guide.md` and `docs/json-events.md`.
- No public API change, no new package, no settings key, no session format change.
