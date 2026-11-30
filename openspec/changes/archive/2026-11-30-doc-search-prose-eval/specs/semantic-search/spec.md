# semantic-search — Markdown section chunking for the prose eval

## Purpose

The optional `semantic_search` tool proves the `embeddings` capability: it embeds the workspace into
a rebuildable cache and ranks it against a natural-language query, so the agent can find code by
what it does rather than by the words it uses. It is off by default, offered only when an
`embeddings` profile resolves, and it never writes its index into the workspace or a session.

## MODIFIED Requirements

### Requirement: The workspace index is a rebuildable cache

The index SHALL be a cache of chunks and their embedding vectors, stored under the Lunate state
root's `cache` directory, keyed by the workspace root and the resolved embeddings model. It SHALL
NOT be written inside the workspace and SHALL NOT be written into a session file, so deleting it
loses nothing but the time needed to embed the workspace again. A missing, unreadable or malformed
cache SHALL be treated as empty and rebuilt, never as an error the model sees.

The index SHALL cover the workspace files `grep` and `find` may see: the `.gitignore` chain
honoured, `.git` and directory symlinks excluded, binary files skipped, files above 256 KiB
skipped. Files other than Markdown SHALL be split into line chunks of at most 40 lines. A Markdown
file (`.md`) SHALL be split by ATX heading into sections: a section starts at a heading of level 1
to 3 — indented by at most three spaces, which is what Markdown allows a heading; four spaces make
the line an indented code block — and runs to the line before the next such heading, so a deeper
heading and a fenced code block never start a section, a section is never split, and the
document's sections cover it whole, including any text before its first heading. A chunk SHALL
carry its path, its 1-based start and end lines, the digest of its text and its vector. A chunk
whose text digest and path are unchanged SHALL be reused instead of being embedded again. The
index SHALL be capped at 2,000 chunks for files other than Markdown and at 20,000 chunks for
Markdown files, both in deterministic path order; a file whose own budget is exhausted SHALL be
skipped without stopping the walk, and the cap SHALL be stated in the search result when it was
reached.

Building and updating the index SHALL happen on the first search call, never at startup, and SHALL
batch the embedding requests (at most 64 inputs per request). A failed rebuild SHALL leave the
previous cache usable.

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

- **GIVEN** a cache file containing invalid JSON
- **WHEN** `semantic_search` runs
- **THEN** the tool treats the cache as empty, rebuilds it and returns hits

#### Scenario: Ignored and binary files are not indexed

- **GIVEN** a workspace whose `.gitignore` excludes `bin/`, one binary file and one matching source
  file
- **WHEN** the index builds
- **THEN** no chunk names a `bin/` path or the binary file, and the source file is indexed

#### Scenario: A Markdown section is never split

- **GIVEN** a Markdown file whose requirement section runs past 40 lines and is followed by a
  scenario heading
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
  at 2,000, and the search result states that the cap was reached
