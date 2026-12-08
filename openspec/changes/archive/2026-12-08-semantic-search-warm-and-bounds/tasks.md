## 1. The code chunk cap setting

- [x] 1.1 `settings-schema.json` gains `tools.semanticSearch.maxChunks` (integer, default `2000`,
  user scope) whose description says it bounds the non-Markdown chunk count and that the Markdown
  budget is separate; `scripts/docs-sync --write` regenerates `docs/settings.md`.
- [x] 1.2 `SettingsStore` reads the `tools.semanticSearch` section into a public
  `SemanticSearchSettings` record on `ToolsSettings`; a non-positive value is a settings problem.
  `SettingsSchemaTests` probes the new key and `SettingsStoreTests` covers the bad value.
- [x] 1.3 `SemanticIndex` takes the cap as a constructor value (default `MaxChunks` 2,000) and
  `CollectSources` uses it for files other than Markdown; Markdown keeps 20,000.
  `SemanticIndexTests` proves a smaller cap indexes exactly that many code chunks and still indexes
  every Markdown section.

## 2. Warming at session start

- [x] 2.1 `SemanticIndex` gains a lock-guarded warm-up: `WarmAsync(client, onUsage, ct)` walks,
  publishes cache-hit chunks, embeds in batches, publishes each batch's vectors and the skips, saves
  the cache and records `Completed`; a cancellation or failure records `Failed` silently, so no
  task exception is unobserved.
- [x] 2.2 `SemanticIndex.SearchAsync` uses the published snapshot without waiting while the warm-up
  runs, and the existing synchronous `EnsureAsync` for `None`/`Completed`/`Failed`.
  `SemanticSearchResult` carries `SemanticIndexProgress?` and `SemanticSearchTool.Render` prints the
  progress line; a warming search with no hit yet returns that line, not the "no files" result.
- [x] 2.3 `SemanticSearchTool.Warm(ct)` and `HarnessFactory.WarmSemanticIndex(tools, ct)`;
  `InteractiveSession`, `PrintMode` and `AcpMode` call it after composing the main tool registry,
  and only there.
- [x] 2.4 `SemanticIndexTests` covers: warm starts and completes with the session-independent index;
  a search during a gated warm-up returns the published chunks plus the progress numbers without
  waiting; a failed warm-up is retried by the next search and reports the provider reason;
  `SemanticSearchSessionTests` (or `OptionalToolStartupTests`) covers that a composed session starts
  an embeddings request before any prompt.

## 3. The incomplete-index marker

- [x] 3.1 `SemanticSearchTool.Render` prints `[index capped at N chunks
  (tools.semanticSearch.maxChunks); part of the workspace is not indexed]` when `IndexCapped`.
- [x] 3.2 `SemanticSearchToolTests` asserts the marker names the setting and says the index is
  incomplete.

## 4. `lunate index status` and `lunate index clear`

- [x] 4.1 `SemanticIndex` exposes the cache directory, the per-workspace file prefix and a reader for
  one cache file's model, input token limit and chunk count.
- [x] 4.2 `IndexCommand` implements `status` and `clear`: workspace from the working directory,
  `LunateHome.StoreOutsideWorkspace` first, exit 0/1/2, its own usage line, a `--json`-free output
  that formats sizes and counts with `CultureInfo.InvariantCulture`.
- [x] 4.3 `Cli.Run` dispatches `index`, and `CliHelp` lists both commands with one description line.
- [x] 4.4 `IndexCommandTests` covers: status lists the model, chunk count and path; status with no
  cache creates nothing and sends no request; clear deletes only this workspace's cache and leaves
  another workspace's and the workspace's own files; clear with nothing; the usage error; and the
  `LUNATE_HOME`-inside-workspace refusal.

## 5. Documentation and release note

- [x] 5.1 `docs/models-and-providers.md`'s `embeddings` section states the upload, the local cache,
  the cap setting and the two commands.
- [x] 5.2 `docs/cli.md` lists `lunate index status` and `lunate index clear`, and the generated
  `docs/settings.md` carries the new key.
- [x] 5.3 `changes/<pull-request>.md` holds the release note, committed before the archive.

## 6. Verification

- [x] 6.1 Build `src/Lunate.Coding` and `tests/Lunate.Coding.Tests` in Release; run the test classes
  named above plus `SettingsSchemaTests` and `CliTests`.
- [x] 6.2 `dotnet csharpier format .`, then `dotnet csharpier check .`; `openspec validate --all
  --strict`.
- [x] 6.3 Sync the `semantic-search` delta, then archive as the last commit with `openspec archive
  semantic-search-warm-and-bounds --yes`.
