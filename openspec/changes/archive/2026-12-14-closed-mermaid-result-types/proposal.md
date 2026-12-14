## Why

The Mermaid renderer documents exactly two outcomes — a drawing or the reason the source was not
drawn — and the sequence parser only ever produces messages and notes. Neither set is closed in the
compiler: `MermaidRenderResult` is an open abstract class and `SequenceStatement` an open abstract
record. A newly added result or statement therefore compiles while a host silently draws nothing, or
the TUI's fallback-then-cast adapter throws `InvalidCastException` on a result it never expected.

## What Changes

- `MermaidRenderResult` becomes a C# 15 `closed` class, so `MermaidDiagramResult` and
  `MermaidFallbackResult` are the whole set and a host's dispatch is checked for exhaustiveness. The
  public shape is unchanged: the two sealed results and their members stay as they are, and the type
  is still the abstract base a consumer names.
- The TUI's fence adapter and the `MermaidTape` tool match both result cases explicitly instead of
  testing for the fallback and casting everything else.
- `SequenceStatement` becomes a C# 15 union over `SequenceMessage` and `SequenceNote`; the parser
  constructs those cases and `SequenceDraw` dispatches with an exhaustive match. The types are
  internal, so no public API changes.
- Tests pin both invariants: a result is either the drawing or the reason, never both and never
  neither, and a sequence dispatch switch has no fallback arm so an unhandled case fails to compile.
- The package README and the C# 15 inventory name the two closed sets instead of describing them as a
  future slice.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `mermaid-terminal`: the renderer's result and the sequence statement set are closed, so a host's
  dispatch over either is compile-time exhaustive and an unhandled variant cannot silently draw
  nothing.

## Impact

- `src/Mermaid.Terminal/Rendering/RenderResult.cs`,
  `src/Mermaid.Terminal/Sequence/SequenceParser.cs` and `SequenceDraw.cs`,
  `src/Lunate.Tui/Mermaid/MermaidDiagram.cs`, `tests/tools/MermaidTape/Program.cs`.
- Tests: `tests/Mermaid.Terminal.Tests/Rendering/MermaidRendererTests.cs`,
  `tests/Mermaid.Terminal.Tests/Sequence/MermaidSequenceTests.cs`,
  `tests/Lunate.Tui.Tests/Mermaid/MermaidAdapterTests.cs`.
- Docs: `src/Mermaid.Terminal/README.md`, `docs/dev/csharp-15.md`.
- No new dependency, no public API entry added or removed, and the documented grammar, drawing and
  fallback reasons are unchanged.
