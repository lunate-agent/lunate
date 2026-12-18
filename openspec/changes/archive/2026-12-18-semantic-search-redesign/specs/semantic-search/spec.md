## MODIFIED Requirements

### Requirement: The workspace index is a rebuildable cache

The index SHALL be a cache of chunks and their embedding vectors, stored as a SQLite database under
the Lunate state root's `cache` directory, keyed by the workspace root and the resolved embeddings
model. The key's root SHALL be the one a session resolves — the canonical path, with symlinks
resolved — so a workspace reached through a link and through its target name one cache, never two;
the spelling a caller passes SHALL NOT change the key. The database SHALL record its format version,
the model and the input token limit it was built with, and SHALL hold each chunk's path, its 1-based
start and end lines, the digest of its text, its text and its vector. It SHALL NOT be written inside
the workspace and SHALL NOT be written into a session file, so deleting it loses nothing but the
time needed to embed the workspace again. A missing, unreadable or malformed cache SHALL be treated
as empty and rebuilt, never as an error the model sees. A cache built with a different format
version, model or input token limit SHALL be rebuilt as if no cache existed. A cache write SHALL go
through a temporary database and a replace so a failed write leaves the previous cache usable.

The index SHALL cover the workspace files `grep` and `find` may see: the `.gitignore` chain
honoured, `.git` and directory symlinks excluded, binary files skipped, files above 256 KiB
skipped. Files other than Markdown and without a recognized code language SHALL be split into line
chunks of at most 40 lines. Code files with recognized structure SHALL be split by their structure
into symbol or region chunks rather than fixed line windows: brace-delimited languages by their
top-level brace blocks and nested declarations (types, methods, functions and other declarations),
and Python by its indentation-delimited declarations (`def` and `class`). A structural region that
fits the input token limit SHALL stay one chunk; an oversized structural region SHALL be split into
its nested symbols when it has them, otherwise at line boundaries, so a symbol is not cut by an
arbitrary line window. A Markdown
file (`.md`) SHALL be split by ATX heading into sections: a section starts at a heading of level 1
to 3 — indented by at most three spaces, which is what Markdown allows a heading; four spaces make
the line an indented code block — and runs to the line before the next such heading, so a deeper
heading and a fenced code block never start a section, a section within the input token limit is
never split, and the document's sections cover it whole, including any text before its first
heading.

Every chunk SHALL be bounded by the resolved embedding model's input token limit — the catalog's
context window for that model, lowered by the profile's `contextWindow` when one is set — estimated
from its UTF-8 bytes so that a chunk never knowingly exceeds the limit. A structural region, line
chunk or Markdown section that exceeds the limit SHALL be split at line boundaries into consecutive
chunks; a single line that still exceeds the limit SHALL be split at character boundaries into
consecutive chunks that each fit. A chunk SHALL carry its path, its 1-based start and end lines, the
digest of its text and its vector. A chunk whose text digest and path are unchanged SHALL be reused
instead of being embedded again. The index SHALL be capped at `tools.semanticSearch.maxChunks`
chunks for files other than Markdown — 2,000 when the setting is unset — and at 20,000 chunks for
Markdown files, both in deterministic path order; a file whose own budget is exhausted SHALL be
skipped without stopping the walk. The cap SHALL be stated in the search result when it was reached,
and that marker SHALL say that the index is incomplete and name the setting that bounds it.

Building and updating the index SHALL start in the background at session start in every frontend
when the tool is enabled, and SHALL never block session composition. A recursive file watcher
SHALL watch the workspace while an index is active: a create, modification, deletion or rename
SHALL reconcile the index and its cache in the background, reusing unchanged chunks by path and
text digest and embedding only changed or new chunks, without a full rebuild of the workspace; it
SHALL apply the same excluded-file and chunk-cap rules as the walk and SHALL coalesce a burst of
changes. A watcher that fails or loses events SHALL leave the previous index and cache usable and
SHALL NOT fail the search; the next search SHALL reconcile synchronously. The watcher SHALL stop
when the index's session is cancelled or the index is disposed.
The warm-up's completion SHALL be observable: the tool the frontend warms SHALL expose the
background task, and the interactive session SHALL expose it, so a caller that needs the index ready
waits for that task instead of deriving the index's state from a cache file's path or existence.
That observability SHALL NOT make composition or a search wait for the warm-up.
Updating it SHALL also happen on a search: a search walks the workspace and re-embeds changed
chunks, so an edit made during the session is indexed by the next search. A search issued before
the warm-up is ready SHALL NOT wait for it: it SHALL rank the chunks already available — the
cache's chunks plus the chunks embedded so far — and SHALL state how far the index has got as the
number of chunks embedded of the number discovered. A search whose only outcome is that state SHALL
return that state rather than a "no files" result. A warm-up that fails SHALL leave the previous
cache usable and SHALL be silent; the next search SHALL rebuild synchronously, so the failure is
reported there with the provider's reason. Embedding requests SHALL be batched (at most 64 inputs
per request).

#### Scenario: The first search builds the index and the second reuses it

- **GIVEN** a workspace with two changed-eligible files and a missing cache
- **WHEN** `semantic_search` runs twice with no file change between the calls
- **THEN** the first call embeds every chunk, the second call embeds none, and both return the same
  hits

#### Scenario: A changed file is re-embedded, the rest are reused

- **GIVEN** a built index
- **WHEN** one file's text changes and `semantic_search` runs
- **THEN** only that file's chunks are embedded again and the other chunks keep their vectors

#### Scenario: A deleted cache costs time, not state

- **GIVEN** a built index whose cache directory is deleted
- **WHEN** `semantic_search` runs
- **THEN** the tool rebuilds the index and returns hits, and no session file or workspace file is
  changed

#### Scenario: A corrupt cache is rebuilt

- **GIVEN** a cache file containing bytes that are not a SQLite database
- **WHEN** `semantic_search` runs
- **THEN** the tool treats the cache as empty, rebuilds it and returns hits

#### Scenario: The cache is a SQLite database

- **GIVEN** a workspace with indexed files
- **WHEN** the index builds and the cache file is inspected
- **THEN** the cache is a SQLite database recording the model, input token limit and chunks, and no
  JSON cache file is written

#### Scenario: Ignored and binary files are not indexed

- **GIVEN** a workspace whose `.gitignore` excludes `bin/`, one binary file and one matching source
  file
- **WHEN** the index builds
- **THEN** no chunk names a `bin/` path or the binary file, and the source file is indexed

#### Scenario: Code files are chunked by their symbols

- **GIVEN** a source file with two brace-delimited declarations and another with two
  indentation-delimited Python definitions
- **WHEN** the index builds
- **THEN** each declaration is its own chunk with its exact line range, and no fixed line window
  splits a declaration

#### Scenario: An oversized symbol is split without arbitrary line windows

- **GIVEN** a code file whose class exceeds the embedding model's input token limit and contains
  several methods that each fit
- **WHEN** the index builds
- **THEN** the class is split at its method boundaries and no chunk exceeds the limit

#### Scenario: A structural region over the input limit is split

- **GIVEN** a code file with one symbol longer than the embedding model's input token limit and no
  nested symbols
- **WHEN** the index builds
- **THEN** the symbol is split at line boundaries into consecutive chunks that each fit the limit

#### Scenario: A Markdown section is never split

- **GIVEN** a Markdown file whose requirement section runs past 40 lines but within the embedding
  model's input token limit, and is followed by a scenario heading
- **WHEN** the index builds
- **THEN** one chunk runs from the requirement's heading to the last line before the next heading,
  and no chunk boundary falls inside the section

#### Scenario: An indented heading starts its own section

- **GIVEN** a Markdown file whose section is followed by an ATX heading of level 1 to 3 indented by
  one, two or three spaces, and then by a `#` line indented by four
- **WHEN** the index builds
- **THEN** each indented heading starts its own chunk and the four-space line stays content of the
  chunk before it

#### Scenario: A heading in a fenced block starts no section

- **GIVEN** a Markdown section containing a fenced code block whose lines start with `#`
- **WHEN** the index builds
- **THEN** those lines stay in the section's chunk and start no chunk of their own

#### Scenario: Markdown has its own chunk budget

- **GIVEN** a workspace whose Markdown exceeds 2,000 chunks and whose other files exceed their own
  cap
- **WHEN** the index builds
- **THEN** every Markdown section within the Markdown budget is indexed, the other files are capped
  at `tools.semanticSearch.maxChunks`, and the search result states that the cap was reached and
  that the index is incomplete

#### Scenario: A chunk over the input limit is split and searchable

- **GIVEN** a workspace file whose 40-line chunk would exceed the embedding model's input token
  limit
- **WHEN** the index builds and `semantic_search` runs
- **THEN** the file is embedded as consecutive chunks that each fit the limit, and the region past
  the first chunk's boundary is returned as a searchable hit

#### Scenario: A single line over the input limit is split

- **GIVEN** a workspace file with one line longer than the embedding model's input token limit
- **WHEN** the index builds
- **THEN** the line is split into consecutive chunks that each fit the limit, and no chunk is sent
  over it

#### Scenario: A changed input token limit rebuilds the index

- **GIVEN** a built index
- **WHEN** `semantic_search` runs with the same workspace and model but a different input token
  limit
- **THEN** the cache is not reused and every chunk is embedded again with the new limit

#### Scenario: The warm-up starts with the session

- **GIVEN** `tools.extra` naming `semantic_search` with a resolvable `usages.embeddings` profile
- **WHEN** the session is composed
- **THEN** the index starts embedding the workspace in the background before any search or model
  request, and composition does not wait for it

#### Scenario: A search before the warm-up is ready reports how far it has got

- **GIVEN** a warm-up that has embedded only part of the workspace
- **WHEN** `semantic_search` runs
- **THEN** the result ranks the chunks already embedded, does not wait for the rest, and states how
  many chunks are embedded of how many were discovered

#### Scenario: A failed warm-up is retried by the next search and keeps the cache usable

- **GIVEN** a built index and a warm-up whose embeddings request fails
- **WHEN** `semantic_search` runs
- **THEN** the search rebuilds synchronously, reuses the cached chunks, and reports the provider's
  reason instead of failing silently

#### Scenario: The code chunk cap is the configured setting

- **GIVEN** `tools.semanticSearch.maxChunks` set to a value below the number of code chunks in the
  workspace
- **WHEN** the index builds and `semantic_search` runs
- **THEN** exactly that many code chunks are indexed, and the result says the index is incomplete
  and names `tools.semanticSearch.maxChunks`

#### Scenario: One cache for every spelling of the workspace

- **GIVEN** a workspace whose root is reached both through a symbolic link and through its target
- **WHEN** the index writes its cache for one spelling and `lunate index status` runs with the other
  as its working directory
- **THEN** both name the same cache file, and the command reports the cache instead of "no cached
  index"

#### Scenario: The warm-up's completion is observable

- **GIVEN** a composed session with `semantic_search` enabled
- **WHEN** a caller awaits the warm-up task the session exposes
- **THEN** the task completes after the cache was written, and neither composition nor a search
  waited for it

## ADDED Requirements

### Requirement: The workspace index follows file changes with a watcher

While a session with `semantic_search` enabled has an active index, a recursive file watcher SHALL
observe the canonical workspace root. Events for indexed files SHALL be coalesced and reconciled in
the background: a created or modified file SHALL be re-chunked and only its new or changed chunks
SHALL be embedded, a deleted or renamed-away file SHALL have its chunks removed, and the SQLite
cache SHALL be updated with the resulting set. Unchanged chunks SHALL keep their vectors and SHALL
NOT be embedded again, and a reconcile SHALL apply the same gitignore, binary, size and chunk-cap
rules as the workspace walk. Watching SHALL start with the index in the background, SHALL NOT block
session composition, and SHALL stop when the session is cancelled or the index is disposed. A
watcher failure or overflow SHALL leave the previous index and cache usable and SHALL be silent; the
next search SHALL reconcile synchronously and report any provider failure.

#### Scenario: A watched edit is indexed without a search

- **GIVEN** a warmed index with a watcher and two files
- **WHEN** one file's text changes and the watcher reconciles
- **THEN** only that file's chunks are embedded again, the cache holds the new vectors, and the next
  search embeds only its query and returns the changed file as a hit

#### Scenario: A watched create adds chunks and a watched delete removes them

- **GIVEN** a warmed index with a watcher
- **WHEN** a new source file is created and then deleted
- **THEN** the create embeds the new file's chunks into the index and cache, and the delete removes
  them without re-embedding the other files

#### Scenario: The watcher ignores excluded files

- **GIVEN** a warmed index with a watcher and a `.gitignore` excluding `bin/`
- **WHEN** a file under `bin/`, a binary file or an oversized file changes
- **THEN** the watcher embeds nothing and the index is unchanged

#### Scenario: A burst of changes coalesces

- **GIVEN** a warmed index with a watcher
- **WHEN** one file is written several times in quick succession
- **THEN** the watcher reconciles the final content once without re-embedding the rest of the
  workspace
