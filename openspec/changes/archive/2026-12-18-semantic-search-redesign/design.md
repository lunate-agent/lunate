## Context

`SemanticIndex` currently keeps the workspace index as one JSON document (`SemanticIndexCache`), walks
the workspace at warm-up and on every search, and splits non-Markdown files into fixed 40-line
windows (`SemanticChunks`). ADR-0047 chose the background warm-up and explicitly excluded a file
watcher. The card asks for the redesign now that the tool's value is settled: a file watcher, code
chunking by symbol/region, and a SQLite cache instead of JSON. The repository forbids new NuGet
packages, and the index is a rebuildable cache that must never make a search fail when the cache is
missing, corrupt or unwritable.

## Goals / Non-Goals

**Goals:**

- Keep the in-memory index and SQLite cache current while a session runs, with only changed/new
  chunks embedded.
- Chunk recognized code files by their structural regions instead of arbitrary line windows while
  preserving the token-limit and chunk-cap bounds.
- Store the index as a SQLite database keyed by canonical workspace root and model, preserving the
  `lunate index status` / `lunate index clear` contracts.
- Add no NuGet package, no public API change and no session-format change.

**Non-Goals:**

- No new model/provider wiring, no change to the embeddings wire or the skip semantics.
- No change to Markdown heading chunking or the Markdown/code chunk budgets.
- No language server or full parser dependency for chunking; structure detection is a lightweight
  lexical pass.
- No cross-process watcher coordination or SQLite cache migration from the old JSON format; old
  JSON files are ignored and the cache is rebuilt as SQLite.
- No new setting to disable the watcher.

## Decisions

### D1 — structure-aware code regions

`CodeChunks` produces line ranges for recognized code files:

- **Brace languages** (C#, Java/Kotlin, JS/TS, C/C++, Go, Rust, Swift, Scala, PHP, Dart and similar):
  scan braces lexically, ignoring braces inside comments and strings, to build a tree of
  brace blocks. Top-level blocks and nested declaration blocks are symbol units; contiguous
  non-block lines between them are region units. A unit is kept whole when its estimated tokens fit
  the input limit. An oversized unit that has declaration-like child blocks is split into its header
  and children recursively; otherwise it is split at line boundaries (and a single over-limit line at
  character boundaries). A block whose header looks like a control statement (`if`, `for`, `while`,
  `try`, etc.) is not treated as a symbol to recurse into.
- **Python**: detected `def` / `async def` / `class` lines at their indentation depth build the same
  region tree; module-level code before/between definitions is a region.
- **Unrecognized files and plain text**: keep the existing line windows of at most 40 lines so
  `.txt` files and unsupported formats keep their existing capture cap.
- **Markdown**: unchanged (`MarkdownSections`).

Alternatives rejected: using Roslyn/semantic parsers (loads a heavy dependency for non-C# files and
misses the other first-class languages); splitting every file by blank lines (not symbol-aware);
keeping 40-line windows for code (the card explicitly replaces them).

### D2 — SQLite store without a new package

`SemanticIndexCache` keeps one database per workspace/model at the same cache root and key name
(`<workspace-hash>-<model-hash>.sqlite`). The schema is:

- `meta(id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER, model TEXT, input_token_limit INTEGER)`
- `chunks(id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, start_line INTEGER, end_line INTEGER,
  digest TEXT, text TEXT, vector BLOB)`, indexed on `(path, digest)`.

Vectors are stored as little-endian float32 blob bytes; chunks are read back into the existing
`(path, digest) -> vector` map for reuse. Because the repository forbids new NuGet packages, the
store uses a small internal P/Invoke wrapper over the operating system's SQLite C library, resolved
dynamically: `winsqlite3.dll` / `sqlite3.dll` on Windows, `libsqlite3.dylib` on macOS, and
`libsqlite3.so.0` / `libsqlite3.so` on Linux. The wrapper uses prepared statements and binds text/blob
transactions; no user input is interpolated into SQL.

Writes build the database in a temporary file and replace the target, so a failed write leaves the
previous cache usable. Every read failure (missing, corrupt, wrong version/model/limit, permission,
native library unavailable) is treated as "no cache" and the index rebuilds; `Describe` reports an
unreadable cache as unreadable. `FileFor`/`FilesFor` keep the canonical-root key and enumerate
`*.sqlite`.

Alternatives rejected: adding `Microsoft.Data.Sqlite` (new package, requires asking first, and the
lane has no package cache); a shell-out to the `sqlite3` CLI (not guaranteed on Windows and slower
per operation); keeping JSON (contradicts the card); hand-writing the SQLite file format (large and
error-prone).

### D3 — watcher and reconciliation

`SemanticIndexWatcher` wraps `FileSystemWatcher` on `_root` (recursive, all file/directory events)
and forwards coalesced batches after a short debounce (150 ms). It never runs the embedding work on
the watcher callback thread; it queues paths and invokes a reconcile callback on the index's
serialized update path. Renamed events include old and new paths; directory events, overflow and
watcher errors request a full workspace walk. `FileIndex.IsVisibleFile`/the existing walk filters
ensure ignored, `.git`, symlink, binary and oversized paths never enter the index.

The watcher starts in the background with the warm-up (or with the first synchronous build if a
caller did not warm). It is tied to the cancellation token the session passes to `WarmAsync`, and
`SemanticIndex` is `IDisposable` so tests and callers can stop it deterministically. A reconcile
re-walks the workspace through the existing `CollectSources` (so caps, path order and ignore rules
stay in one place), loads cached and in-memory vectors, embeds only pending chunks with the same
batch/skip logic, swaps the in-memory snapshot atomically under the index lock, and saves the
SQLite cache. A failed watcher reconcile is swallowed and leaves the previous snapshot/cache; the
next search rebuilds synchronously and reports the provider reason, matching the failed warm-up
contract.

Alternatives rejected: emitting watcher events through the extension `FileChangeBus` (that bus only
carries tool-reported mutations and does not observe external edits/creates); incremental per-path
budget bookkeeping (would duplicate the cap walk and make deterministic path order fragile);
awaiting watcher reads on every search (searches already reconcile synchronously and reuse the
cache).

### D4 — concurrency and state

Warm-up, synchronous search reconcile and watcher reconcile share a `SemaphoreSlim` update gate so
only one walk/embed/save runs at a time. A search issued while the warm-up is still `Running` keeps
its existing snapshot-only path and never waits for the gate. After a completed or failed warm-up,
searches take the gate, reconcile and reuse cache vectors; a watcher reconcile running behind a slow
provider simply finishes first. `_ready`, `_discovered`, `_warmCap`, `_warmSkips` are published
under the existing lock; watcher swaps the complete new snapshot rather than publishing partial
batches so a search never ranks a half-reconciled workspace.

### D5 — docs and ADR

`docs/models-and-providers.md` replaces the "no file watcher" and JSON-cache wording with the
watcher, structure-aware chunking and SQLite cache, keeping the upload disclosure, setting and index
commands. A new ADR (0049) supersedes ADR-0047's no-watcher decision and records the watcher,
structure-aware chunking and SQLite store decisions. ADR-0047 is not edited.

## Risks / Trade-offs

- [Native SQLite library missing or blocked on a machine] -> cache open/save fails soft, treated as
  no cache so search still works in memory; `index status` reports unreadable. CI/desktop platforms
  ship SQLite (`winsqlite3.dll`, `libsqlite3`).
- [Watcher misses events or overflows] -> debounce coalesces bursts; error/overflow schedules a full
  walk; every search still reconciles synchronously.
- [Structure heuristics mis-detect an unusual declaration] -> recognized code files fall back to
  line-boundary splitting when no structural regions exist, so no content is lost and the token limit
  still holds; Markdown and text behavior are unchanged.
- [Watcher work steals embeddings during a session] -> same background budget as the warm-up;
  unchanged chunks never re-embed, and the code cap still bounds the index.
- [Watcher outlives a test or session] -> cancellation token registration plus `IDisposable`;
  callbacks swallow teardown errors.

## Migration Plan

Old `.json` cache files are ignored (the new store looks for `.sqlite`); the next search or session
start rebuilds the cache once. `lunate index clear` deletes the current workspace's `.sqlite`
caches; no workspace or session files are touched. Rollback is deleting the `.sqlite` caches and
reverting the change; the index is always rebuildable.

## Open Questions

None. ADR-0047's "no file watcher" decision is intentionally superseded by ADR-0049 created in this
change; no maintainer decision is left open.
