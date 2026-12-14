## Why

Four outcome types still allow states their specs exclude, and one dispatch silently treats an
unknown outcome as "proceed". The session entry set is documented as a fixed list but its public base
is open, so a consumer's exhaustive switch cannot rely on it and the serializer rejects a
nonstandard subtype only at run time. The harness's tool-calling outcome maps every case it does not
name to "run the call", which fails open if a new policy outcome is ever added. The tool-output spill
result is a `(path, tooLarge, error)` record that can carry a pointer and a failure at once. The
clipboard result pairs a status with independent payload fields and the resolver treats every status
it does not name as image data. Two of these are public surfaces; the other two are internal but
shape the loop's fail-closed policy.

## What Changes

- `SessionEntry` becomes a C# 15 `closed` hierarchy: the twelve direct entry records stay the whole
  set, a consumer's switch over them is exhaustive without a fallback, and adding an entry kind fails
  the build until every match handles it. **BREAKING** for downstream code that derived a custom
  `SessionEntry`; custom entry kinds are not in the format spec and extensions already use
  `SessionExtensionEntry`.
- `AgentToolCallingResult` becomes a `closed` hierarchy and the harness's tool-calling dispatch names
  every outcome, with no wildcard: a new outcome must be handled or the build fails, so an unhandled
  outcome can never fall through to "the call proceeds".
- `ToolOutputSpillResult` becomes a union of `Spilled(path)`, `TooLarge` and `Failed(error)`; the
  caller matches all three, so a pointer can no longer arrive beside a failure notice or beside the
  too-large marker.
- `ClipboardImageResult` becomes a union of `Image(data, helper)`, `Empty(helper)`,
  `Unavailable(helper)`, `TooLarge(length, helper)` and `TimedOut(helper)`, each case carrying only
  its own fields; the resolver names every case, so a non-image outcome can never fall through to
  validation and attachment as if it were image data.
- The wire does not move: the session parser still rejects an unknown entry discriminator at run
  time because a newer session file can carry one, and no session file, notice text or tool result
  changes.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `agent-sessions`: the session entry kinds are a closed hierarchy fixed at compile time, while the
  parser still refuses an unknown discriminator at run time.
- `agent-loop`: the harness tool-calling outcome is a closed set whose dispatch names every outcome,
  so an unhandled outcome fails the build instead of letting a call reach approval.
- `agent-tools`: a spill write's outcome is exactly one exclusive case — pointer, too-large or
  failure — and a caller cannot observe a pointer together with a failure notice.
- `images`: the clipboard outcome is exactly one exclusive case carrying only its fields, and the
  resolver refuses every non-image outcome explicitly.

## Impact

- Code: `src/Lunate.Agent/Sessions/SessionEntry.cs`, `src/Lunate.Agent/Loop/AgentHookRecords.cs`,
  `src/Lunate.Agent/Loop/AgentHarness.Tools.cs`, `src/Lunate.Agent/Tools/ToolOutputSpill.cs`,
  `src/Lunate.Coding/Interaction/ClipboardImage.cs`, `src/Lunate.Coding/Tools/ImageInputResolver.cs`.
- Public API: `SessionEntry` and `AgentToolCallingResult` change from an open abstract record to a
  closed one; the set, the case names, the constructors and the matching shape stay as they are, so
  `PublicAPI.Unshipped.txt` keeps its entries for both.
- Tests: `SessionFormatTests`, `AgentHookPointsTests`, `ToolOutputSpillTests`,
  `ToolOutputSpillReadTests`, `SecretAtRestTests`, `ClipboardImageTests`, `ImageInputResolverTests`
  and the clipboard stubs in the print-mode and interactive image tests.
- Docs: `docs/dev/csharp-15.md` lists the new examples.
- No new NuGet packages. No behaviour change in the loop, the session file, the notices or the wire.
