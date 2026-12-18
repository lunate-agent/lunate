## Why

`semantic_search` is now kept for the cases its measurements support, so the index behind it has to
stop paying the old design's costs: every search re-walks the workspace, code files are cut into
fixed 40-line windows that split symbols, and the cache is a whole-file JSON document that is
rewritten on every update. The three redesign pieces make the index cheaper to keep current and the
retrieval regions match the code's structure.

## What Changes

- A recursive file watcher keeps the index current during a session: creates, edits, deletes and
  renames reconcile the index and the SQLite cache in the background, reusing every unchanged chunk
  and embedding only what changed. Composition and searches never wait for the watcher; watcher
  errors fall back to the next search's synchronous reconcile.
- Code files are chunked by their structure — brace-delimited symbols (classes, methods, functions,
  and other declarations) and indentation-delimited Python symbols — instead of fixed 40-line
  windows. A structural region that fits the input token limit stays one chunk; an oversized one is
  split into its child symbols when it has them, otherwise at line boundaries. Markdown keeps its
  heading sections, and unstructured text keeps bounded line windows.
- The index cache is a SQLite database instead of a JSON document, under the same canonical
  workspace/model key and state-root cache directory. The database records the format version, model
  and input token limit in a `meta` table and the chunks (path, lines, digest, text and vector) in a
  `chunks` table. It is written through a temporary file; corrupt or unreadable files are treated as
  empty caches. No new NuGet package is added: the store uses the operating system's SQLite C
  library through a small P/Invoke wrapper.
- `lunate index status` and `lunate index clear` keep their contracts over the new database files.
- Documentation and the semantic-search specification describe the watcher, structure-aware
  chunking and SQLite cache.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `semantic-search`: the workspace index is a SQLite cache; structure-aware chunking replaces line
  windows for code files; a file watcher reconciles the index and cache in the background while the
  session runs; the previous no-watcher wording and cache/corruption wording are updated.

## Impact

- `src/Lunate.Coding/Search/SemanticIndexCache.cs`, new SQLite wrapper: rebuild the cache store as
  SQLite without adding a package.
- New `src/Lunate.Coding/Search/CodeChunks.cs` (or equivalent), `SemanticChunks.cs`: structure-aware
  code regions for brace languages and Python.
- New `src/Lunate.Coding/Search/SemanticIndexWatcher.cs`, `SemanticIndex.cs`: background watcher and
  cache-reusing reconcile.
- `src/Lunate.Coding/Commands/IndexCommand.cs`, tests and docs: status/clear over SQLite and docs
  updates.
- New ADR superseding ADR-0047's no-file-watcher decision.
- No public API change, no session-format change, no new NuGet package.
