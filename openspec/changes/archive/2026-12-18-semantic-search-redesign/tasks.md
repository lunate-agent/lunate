## 1. Structure-aware code chunking

- [x] 1.1 Add failing tests in `SemanticIndexTests` proving C#/brace declarations and Python
  `def`/class declarations become separate symbol chunks, an oversized class splits into its methods,
  an oversized symbol without nested symbols splits at line boundaries, and plain text keeps bounded
  line windows.
- [x] 1.2 Implement the structural region scanner and route recognized code files through it in
  `SemanticChunks`, keeping Markdown sections, token limits, single-line splitting and caps.
- [x] 1.3 Confirm the new structure tests pass and existing Markdown, cap and token-limit tests stay
  green.

## 2. SQLite cache store

- [x] 2.1 Add failing tests proving a built cache is a SQLite database (header/schema/meta/chunks),
  a corrupt or wrong-version cache rebuilds, chunks/lines/vectors round-trip, and status/clear work
  over the database.
- [x] 2.2 Add the internal native SQLite wrapper (dynamic OS library resolution, prepared statements,
  text/blob binding, transactions, read/write) with no new package.
- [x] 2.3 Rewrite `SemanticIndexCache` over the SQLite wrapper: canonical key `.sqlite` files,
  `meta`/`chunks` schema, atomic temp-file save, `Load`, `Save`, `Describe`, `FilesFor`, failure
  fallback.
- [x] 2.4 Update existing cache tests/fixtures for the new format and confirm all SemanticIndex,
  SemanticSearchTool and IndexCommand tests pass.

## 3. File watcher

- [x] 3.1 Add failing tests for a watched edit updating the index/cache without a search, create and
  delete events adding/removing chunks, ignored/binary/oversized events doing nothing, bursts
  coalescing, and search still reconciling after a watcher failure.
- [x] 3.2 Implement `SemanticIndexWatcher` (recursive `FileSystemWatcher`, debounce/coalesce, error
  and overflow fallback) and `FileIndex.IsVisibleFile` for cheap exclusion checks.
- [x] 3.3 Wire the watcher into `SemanticIndex`: start with warm-up/first build, serialize reconcile
  with the update gate, reuse cached/in-memory vectors, swap snapshot atomically, save SQLite,
  cancellation and disposal stop the watcher; expose test-friendly internal state/wait seam.
- [x] 3.4 Confirm watcher tests pass and the existing warm-up/progress/failure tests stay green.

## 4. Docs, verification, archive

- [x] 4.1 Update `docs/models-and-providers.md` (and any guide wording) for the watcher,
  structure-aware chunking and SQLite cache while keeping the upload disclosure, cap setting and
  index commands.
- [x] 4.2 Run the touched test classes and Release builds; run `dotnet csharpier format .` and the
  fast gate (`dotnet csharpier check .`, `openspec validate semantic-search-redesign --type change
  --strict`, `openspec validate --all --strict`).
- [x] 4.3 Write `changes/<pr-number>.md` with the user-facing release note, commit it.
- [x] 4.4 Sync delta specs and archive the change as the last commit; verify the archive commit is
  last and `openspec validate --all --strict` is green.
