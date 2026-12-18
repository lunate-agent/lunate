# ADR-0049: The semantic index watches the workspace and chunks code by structure into SQLite

- Status: accepted — 2026-12-18 (records the decision on #1104)
- Date: 2026-12-18
- Supersedes: ADR-0047 (the semantic index lifecycle, warm-up, caps, commands and the no-watcher
  decision are restated here with the watcher and store redesign)
- Refs: #1104 (this decision), #1103/#1028 (warm-up and cap), ADR-0047 (superseded)

## Context

ADR-0047 settled the semantic index lifecycle: warm in the background at session start, never make a
search wait for the warm-up, keep the code chunk cap as `tools.semanticSearch.maxChunks`, report
progress, expose `lunate index status`/`lunate index clear`, and disclose the upload. It explicitly
chose **no file watcher** and retained fixed 40-line windows for code files and a JSON cache under
the state root.

The card now asks for the redesign behind `semantic_search`: a file watcher so the index keeps up
without a full rebuild, structure-aware code chunking per symbol or region instead of line windows,
and a SQLite store instead of the JSON index. The repository forbids adding a NuGet package, the
index must remain a rebuildable cache that never makes a search fail, and the existing cache
commands, caps, ignore rules and upload disclosure must keep working.

## Decision

1. **The index warms in the background at session start in every frontend.** Composition never waits
   for it, and a search issued while the warm-up is running ranks the chunks already embedded and
   reports progress (embedded chunks of discovered chunks) instead of waiting. A failed warm-up is
   silent, leaves the previous cache usable, and is retried synchronously by the next search, which
   reports the provider's reason. Embedding requests stay batched at most 64 inputs.
2. **A recursive file watcher keeps an active index current.** While a session with
   `semantic_search` enabled has an index, the watcher observes the canonical workspace root,
   coalesces bursts of creates, modifications, deletes and renames, and reconciles in the background.
   A reconcile reuses every unchanged chunk by path and text digest, embeds only new or changed
   chunks, drops deleted paths, applies the same gitignore/binary/size/chunk-cap rules as the walk,
   and updates the SQLite cache. The watcher starts in the background, stops with the session's
   cancellation or the index's disposal, and never blocks composition. Watcher failures and
   overflows leave the previous index and cache usable and stay silent; the next search reconciles
   synchronously.
3. **Code files are chunked by structure, not line windows.** Recognized brace-delimited languages
   are chunked by their brace-delimited declarations (types, methods, functions, nested symbols) and
   Python by its indentation-delimited `def`/`class` declarations; gaps between symbols are region
   chunks. A structural region within the model's input token limit stays whole; an oversized region
   splits into its nested symbols when it has them, otherwise at line boundaries, and a single
   over-limit line splits at character boundaries. Unrecognized/plain text keeps bounded 40-line
   windows, Markdown keeps its ATX heading sections, and the input token limit and chunk caps
   (`tools.semanticSearch.maxChunks` for code, 20,000 for Markdown) still bound every chunk.
4. **The cache is a SQLite database.** One SQLite database per canonical workspace root and model
   lives under the state root's `cache/semantic-index/` directory, named by the workspace/model
   hashes. It records format version, model and input token limit in a `meta` table and each chunk's
   path, line range, digest, text and vector in a `chunks` table. Writes go through a temporary file
   and replace so a failed write leaves the previous cache usable. Missing, unreadable, corrupt or
   differently-keyed caches are treated as empty and rebuilt; `lunate index status` reports an
   unreadable cache as unreadable and `lunate index clear` deletes exactly this workspace's cache
   databases. The store uses the operating system SQLite C library through an internal P/Invoke
   wrapper (no new NuGet package), and cache failures remain non-fatal to search.
5. **The existing bounds, commands and disclosure stay in force.** The code chunk cap remains
   `tools.semanticSearch.maxChunks` (default 2,000), Markdown keeps its 20,000 budget, a capped
   result says the index is incomplete and names the setting, `lunate index status`/`clear` keep
   their contracts without embedding, and the documentation states that enabling `semantic_search`
   uploads indexed file text to the `usages.embeddings` provider and names the cap and the two
   commands.

## Consequences

- An edit is indexed in the background without waiting for a search, and the SQLite cache is ready
  for the next session. A search still reconciles synchronously, so a missed watcher event cannot
  hide an edit.
- Watcher-triggered embeddings are background work with no run to attribute them to, like the
  warm-up; run-charged search embeddings are unchanged.
- The store needs an OS SQLite library (`winsqlite3.dll` on Windows, `libsqlite3` on macOS/Linux).
  If it is unavailable, cache reads/writes are treated as a missing cache and search works from
  memory; `index status` reports the cache unreadable.
- Old JSON cache files are ignored and rebuilt as SQLite once. The cache remains disposable; no
  workspace or session state depends on it.
- Structure detection is lexical rather than a language server; unusual syntax falls back to
  line-boundary splitting within the token limit, so no indexed text is lost.
