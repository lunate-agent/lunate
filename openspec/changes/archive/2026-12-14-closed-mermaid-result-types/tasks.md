# Tasks

## 1. The Mermaid result is a closed set

- [x] 1.1 Add a failing `MermaidRendererTests` case: a drawn source and an undrawable source each
      match exactly one arm of a two-arm switch over `MermaidRenderResult`, never both and never
      neither.
- [x] 1.2 Mark `MermaidRenderResult` `closed` (C# 15); keep the two sealed results and the
      `private protected` constructor unchanged.
- [x] 1.3 Add a failing `MermaidAdapterTests` fallback-adapter case: an unsupported diagram renders
      the label, the source lines and the `mermaid: <reason> — showing the source` note.
- [x] 1.4 Make `Lunate.Tui`'s `MermaidDiagram.RenderFence` a two-arm switch over the closed result,
      and do the same in `tests/tools/MermaidTape/Program.cs`; no unconditional cast remains.

## 2. The sequence statements are a closed set

- [x] 2.1 Add a failing `MermaidSequenceTests` case with a two-arm helper switch over
      `SequenceStatement` and a reflection check that the set is a union of sealed cases in one
      assembly; retain `A_sequence_draws_participant_boxes_lifelines_messages_and_notes`.
- [x] 2.2 Replace the abstract `SequenceStatement` record with a C# 15 union over
      `SequenceMessage` and `SequenceNote`, and make `SequenceDraw` dispatch with one exhaustive
      switch over the union; project `Statement.Value` where the tests filter by case type.

## 3. Docs, changelog and archive

- [x] 3.1 `src/Mermaid.Terminal/README.md`: show the closed result matched by a two-arm switch, and
      keep the ASCII example's rendered output unchanged.
- [x] 3.2 `docs/dev/csharp-15.md`: describe the two sets as closed now, not as a future slice.
- [x] 3.3 `changes/<pr>.md`: the release note under `### Changed`.
- [x] 3.4 `dotnet csharpier format .`, `openspec validate --all --strict`, sync the delta spec, then
      `openspec archive closed-mermaid-result-types --yes` as the last commit.
