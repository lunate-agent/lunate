## Context

`Mermaid.Terminal` returns one `MermaidRenderResult` from `MermaidRenderer.Render`; `Lunate.Tui`'s
fence adapter and the `MermaidTape` test tool are its only hosts. A sequence fence is parsed into a
`SequenceModel` whose `Statements` are `SequenceStatement`s, and `SequenceDraw` dispatches over them.
Both sets are described as complete in prose but are open in the compiler.

```text
   Lunate.Tui ─── MermaidDiagram.RenderFence ──┐
                                               │  MermaidRenderer.Render
   MermaidTape ── Program                     ─┤        │
                                                       ▼
                                        ┌──────────────────────────────┐
                                        │ Mermaid.Terminal             │
                                        │  MermaidRenderer             │
                                        │    └─ MermaidRenderResult    │
                                        │        ├─ MermaidDiagramResult
                                        │        └─ MermaidFallbackResult
                                        │  SequenceParser              │
                                        │    └─ SequenceModel          │
                                        │        └─ SequenceStatement  │
                                        │            ├─ SequenceMessage
                                        │            └─ SequenceNote   │
                                        │  SequenceDraw (dispatch)     │
                                        └──────────────────────────────┘
```

The two hosts already switch on the result in practice, but as "fallback, else cast", and
`SequenceDraw` has a two-arm switch with no compiler check that it is the whole set. The diagram is
the reachable surface of this change; the parser, layout and glyph code are untouched.

## Goals / Non-Goals

**Goals:**

- `MermaidRenderResult` is `closed`, so its two results are the whole set and a host's `switch` is
  exhaustive without a `default` arm.
- `SequenceStatement` is a union over `SequenceMessage` and `SequenceNote`, so a dispatch over it is
  exhaustive and a new case is a compile error at every dispatch.
- The TUI and `MermaidTape` match both result cases explicitly; no unconditional cast remains.
- A result is either the drawing or the reason, and the tests pin that plus the sequence dispatch.

**Non-Goals:**

- No new result variant or sequence statement, and no grammar, layout, glyph or fallback-reason
  change.
- No public API member added, removed or renamed: `closed` is implicitly abstract, so the public
  surface is the shape it already had (ADR-0042 measured this).
- No ADR-level decision: the shapes are the ones ADR-0042/ADR-0043 already settled, applied to an
  internal set and a public result base that ADR-0039 already defines as two alternatives.
- No new package or dependency.

## Decisions

**`closed`, not a union, for `MermaidRenderResult`.** The base carries the real `Lines`/`Width` and
`Source`/`Reason` on its two cases, and it is a shipped public base type. A union would replace that
public shape with a wrapper and an `object` `Value`; `closed` fixes the direct descendants while
leaving the class contract intact. ADR-0042 measured exactly this comparison. The type is made
`closed` and the `private protected` constructor stays, so the source and binary shape of the two
sealed results does not move.

**A union for `SequenceStatement`.** The type is internal, carries no state on the base and its two
cases are already records with their own fields. The repository's union rule (ADR-0043) makes it the
right shape: the cases `SequenceMessage` and `SequenceNote` stay the real records, `SequenceDraw`
matches the union, and the base record is deleted. The parser's `statements.Add(new SequenceNote(...))`
keeps compiling through the union's implicit conversion.

**Dispatch, never fallback-then-cast.** The TUI adapter becomes one switch expression over both result
cases. `MermaidTape` does the same in its print loop. The sequence drawing matches both statement
cases in one switch with no `_` arm. Under a closed set or a union, a new variant is then a build
error at every dispatch instead of a silently skipped drawing or an `InvalidCastException`.

**Pin the invariants with tests, not reflection of the current case count.** The result test matches a
drawing and a fallback through a two-arm switch and asserts exactly one arm matched; the switch is
the compile-time proof that the result set is exactly those two. The sequence test matches both cases
through a two-arm helper switch and reflects the union's case set (each case sealed, in the same
assembly), so adding a third case breaks the test's compilation and its reflection assertion.

## Risks / Trade-offs

- `closed` is not transitive. The two direct descendants are sealed and have no further descendants,
  so one `closed` on the base is enough; a future intermediate result type must be `closed` itself.
- `Enumerable.OfType<T>` over a union never matches (ADR-0043). The sequence test that filtered
  statements with `OfType<SequenceMessage>` projects `Value` first; production code does not use
  `OfType` over the statement set.
- PublicApiAnalyzers must stay quiet. `closed` on an abstract class reports the same entries as the
  `abstract` class it replaces (ADR-0042's measurement); the API files are not edited, and the build
  proves it.
