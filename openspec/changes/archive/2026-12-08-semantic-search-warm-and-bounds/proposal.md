## Why

`semantic_search` builds its index lazily on the first search, so the first search pays the whole
embedding cost, and the tool hides two bounds that decide what it can find: the code chunk cap is
the constant `SemanticIndex.MaxChunks = 2_000` (about 80k lines of code) and a capped result says
nothing about how much of the workspace was left out. Enabling the tool also uploads the workspace
to the embeddings provider, and no documentation states that.

#1028's design plus #1060/#1089 measured the tool's benefit as real but small, so its bounds and its
cost have to be visible and tunable rather than constants nobody can see.

## What Changes

- With `semantic_search` enabled, the index starts warming in the background at session start in
  every frontend (interactive, print, ACP). No file watcher is added. A search that arrives before
  the warm-up is done answers from the chunks already embedded and states how far the index has
  got, instead of waiting for the whole walk.
- The code chunk cap becomes the setting `tools.semanticSearch.maxChunks` (default 2_000); the
  Markdown budget stays its own 20_000 constant. A result whose index hit a cap says that the index
  is incomplete, and which cap it hit.
- Two commands: `lunate index status` reports the caches for the current workspace (model, chunks,
  bytes, input token limit, path) and `lunate index clear` deletes them.
- Documentation states that enabling `semantic_search` uploads the workspace's file text to the
  embeddings provider, and names the new setting and commands.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `semantic-search`: the index warms at session start instead of only on the first search, a
  pre-ready search reports progress, the code chunk cap is a setting, a capped result says the
  index is incomplete, and `lunate index status` / `lunate index clear` report and clear the
  workspace's cache. A new requirement states that the documentation and the tool's own surfaces
  say the workspace is uploaded to the embeddings provider.

## Impact

- `src/Lunate.Coding/Search/SemanticIndex.cs`: a background warm-up with published progress, a
  per-instance code chunk cap, and a cache summary reader for the command.
- `src/Lunate.Coding/Tools/SemanticSearchTool.cs`: the new markers, the warming result and the
  start-of-session warm seam.
- `src/Lunate.Coding/Sessions/HarnessFactory.cs`, `InteractiveSession`, `PrintMode`, `AcpMode`: the
  warm-up starts once per session composition with the resolved setting.
- `src/Lunate.Coding/Settings/*` and `settings-schema.json`: the new `tools.semanticSearch.maxChunks`
  key, which regenerates `docs/settings.md`.
- `src/Lunate.Coding/Commands/IndexCommand.cs` and `Cli`/`CliHelp`: the two commands.
- `docs/models-and-providers.md`, `docs/cli.md`: the upload statement, the setting and the commands.
- No new package, no session-format change, no public API change outside `Lunate.Coding` (which has
  no `PublicAPI` file).
