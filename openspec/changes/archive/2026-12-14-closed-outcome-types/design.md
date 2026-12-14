## Context

Four outcome types carry more states than their producers create:

- `SessionEntry` (`src/Lunate.Agent/Sessions/SessionEntry.cs`) is a public abstract record with
  twelve sealed direct records. The session format enumerates the kinds, the parser accepts exactly
  the declared discriminators and the writer rejects any other subtype only at run time.
- `AgentToolCallingResult` (`src/Lunate.Agent/Loop/AgentHookRecords.cs`) is a public abstract record
  with a private constructor and the two cases `Proceed` and `Block`; the harness dispatch
  (`AgentHarness.Tools.ApplyToolCallingAsync`) ends in `_ => (args, null)`, which continues to
  approval.
- `ToolOutputSpillResult` (`src/Lunate.Agent/Tools/ToolOutputSpill.cs`) is an internal
  `(string? Path, bool TooLarge, string? Error)` record struct; the caller checks each field
  independently, so a contradictory value would emit a failure notice and still return a pointer.
- `ClipboardImageResult` (`src/Lunate.Coding/Interaction/ClipboardImage.cs`) pairs a status enum with
  `Data`, `Helper` and `Length`; `ImageInputResolver.ReadClipboardAsync` names four statuses and
  treats everything else as image data.

C# 15 gives two shapes for a fixed set: `closed` keeps the real classes and fixes the direct
descendants, and `union` replaces the base with a wrapper over its case records. The repository
already uses both ([`docs/dev/csharp-15.md`](../../../docs/dev/csharp-15.md)); ADR-0041 sets
`net11.0` and ADR-0043 records that contract families are unions.

```mermaid
flowchart LR
  subgraph Agent["Lunate.Agent"]
    SE[SessionEntry closed]
    TR[ToolCallingResult closed]
    SR[ToolOutputSpillResult union]
    S1[SessionFormat read/write]
    H1[AgentHarness.Tools dispatch]
  end
  subgraph Coding["Lunate.Coding"]
    CR[ClipboardImageResult union]
    R1[ImageInputResolver]
  end
  S1 -->|writes/reads one| SE
  H1 -->|matches by name| TR
  H1 -->|matches by name| SR
  R1 -->|matches by name| CR
```

## Goals / Non-Goals

**Goals:**

- Each set is closed in the compiler: a consumer's match over it is exhaustive without a fallback,
  and a new case fails the build until every match handles it.
- No case can carry a field another case owns; contradictory combinations are unrepresentable.
- Runtime behaviour, wire format, notice text and session bytes stay unchanged.

**Non-Goals:**

- No new wire format or session schema: the parser keeps rejecting unknown discriminators at run
  time, because a newer file can still carry one.
- No change to the contract's unions (`AgentEvent`, `ExtensionEvent`, the hook-result families).

## Decisions

### 1. `SessionEntry` and `AgentToolCallingResult` become `closed`, not unions

Both are public bases whose cases are real records consumers construct and match by name. A union
would replace the base with a wrapper and change every signature from `SessionEntry` to the union
wrapper; `closed` keeps the type, the case names and the constructors, and only fixes the set. A
closed class is implicitly abstract, so the base's `abstract` modifier and, for
`AgentToolCallingResult`, the private constructor are removed — the compiler enforces the closure
that the private constructor only approximated.

### 2. The two internal outcome types become unions

`ToolOutputSpillResult` and `ClipboardImageResult` are internal, so a wrapper changes no external
shape. A union is the shortest statement of "exactly one of these", and the compiler rejects a case
field that another case owns: `Spilled` carries the path, `TooLarge` carries nothing,
`Failed` carries the error; `Image` carries bytes and the helper, the other clipboard cases carry
only their own fields. The static factory methods on `ClipboardImageResult` collide with the case
names, so construction moves to the case records (`new ClipboardImageResult.Empty(helper)`), the
same idiom the contract's hook results already use.

### 3. The dispatch names every case

`AgentHarness.Tools.ApplyToolCallingAsync` loses its wildcard: `Proceed` with mutated arguments and
`Proceed` with none get their own arms beside `Block`, and the compiler now requires a new outcome to
be handled. `Spill` and `ReadClipboardAsync` match their union's cases in one switch each, so a
failure can no longer be accompanied by a pointer and a non-image clipboard outcome can no longer
reach the validation and attachment path.

### 4. The compile-time assertion is a test, not documentation

Each closed set gains a test that matches it exhaustively with no wildcard and asserts the shape
through reflection (every direct subtype sealed for `SessionEntry`; every union constructor's case
type for the two unions). The match is what fails the build when a case is added; the reflection
assertion pins the set a later change might quietly grow.

## Risks / Trade-offs

- [A downstream consumer derived its own `SessionEntry`] → Custom entry kinds are not in the session
  format, extensions use `SessionExtensionEntry`, and the card accepts the break; the type's own
  documentation says the twelve records are the whole set.
- [A future producer returns a contradictory clipboard result] → It cannot: a union value is exactly
  one case, and the case's shape is what the resolver matches.
- [The compile-only assertions drift into "tests that test the compiler"] → Each one also asserts a
  runtime fact (the notice, the marker, the attachment, the parse error), so a regression fails
  behaviourally too.

## Migration Plan

No migration: no persisted data, wire field or notice text changes. Rolling back the change restores
the open base and the independent fields without touching a session file.

## Open Questions

None.
