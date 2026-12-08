## Context

`SemanticIndex` builds on the first `semantic_search` call: it walks the workspace, reuses the cache
by `(path, digest)`, embeds the rest in batches of 64 and saves the cache. The code chunk cap is the
constant `MaxChunks = 2_000`, Markdown has its own 20_000, and `SemanticSearchTool.Render` prints
`[index capped at 2000 chunks]` without saying what was lost. No documentation says the workspace's
text leaves the machine. The tool is composed by three frontends (`InteractiveSession`, `PrintMode`,
`AcpMode`) through `HarnessFactory.CreateTools`, each of which already resolves the
`usages.embeddings` profile through an `EmbeddingsBinding`.

The archived `semantic-search` design (D4) deliberately said "never at startup" so that a run which
never searches pays nothing. #1028's measurement plus #1060/#1089 changed the balance: the tool's
benefit is real but small, so the first search should not pay the whole cost, and the user must be
able to see and bound what the index covers and costs. This design rewrites that one decision.

## Goals / Non-Goals

**Goals:**

- The index warms in the background at session start in every frontend, with no file watcher.
- A search during the warm-up answers from what is embedded and reports progress; it never blocks on
  the walk.
- The code chunk cap is `tools.semanticSearch.maxChunks`; a capped result says the index is
  incomplete and names the setting.
- `lunate index status` / `lunate index clear` report and delete the current workspace's caches.
- The docs state the upload, the cap and the commands.

**Non-Goals:**

- No file watcher and no incremental refresh between searches beyond the existing per-search walk.
- No change to the cache format, the chunking rules, the embedding wire, the skip semantics or the
  session format.
- No `--json` for the two commands, no new package, no new capability spec.
- The warm-up is not charged to a run: at composition there is no run to attribute usage to. The
  search's own embeddings still are.

## Decisions

### D1 — the warm-up is started by the frontends, not by the tool constructor

`SemanticSearchTool.Warm(ct)` starts `SemanticIndex.WarmAsync`, and each frontend calls
`HarnessFactory.WarmSemanticIndex(tools, ct)` right after it composes the main tool registry. The
constructor stays side-effect free, so a unit test that builds a tool (or passes an explicit index)
never starts a network call, and `CreateWorkspaceTools`'s per-root child compositions do not warm
every child root.

Alternative rejected: warming from the constructor. It makes every test that constructs the tool
race a background task and would fire embedding requests during child-workspace composition.

Alternative rejected: warming inside `CreateTools` with a flag. It spreads the flag through a
factory that also builds child roots; the explicit call at each of the three session compositions
says where "session start" is.

### D2 — progressive publication, never a wait

`SemanticIndex` keeps a lock-guarded snapshot: the chunks that already have vectors (cache hits
plus embedded batches), the source count once the walk is done, whether the code or Markdown cap
was hit, and the warm-up's state (`None`, `Running`, `Completed`, `Failed`). Batches publish their
vectors after each successful request, so a search during the warm-up sees a growing index.

`SearchAsync` branches once on the state:

- `Running` — embed the query, rank the published chunks, attach a `SemanticIndexProgress` (embedded
  of discovered) and do not wait for the task.
- `None`, `Completed` or `Failed` — run the existing synchronous `EnsureAsync`. Together they cover
  today's first-search build, the post-warm search that must see a mid-session edit (the existing
  "changed file is re-embedded" scenario), and the retry after a failed warm-up, which then reports
  the provider's reason through the tool's existing error path.

The warm-up catches everything: a cancellation or a transport failure becomes `Failed` (silent), so
no unobserved task exception reaches the process. A failure never feeds `SemanticSearchResult`
itself; only the next search's `EnsureAsync` reports it.

Alternative rejected: awaiting the warm-up task on search. It turns the first search into the same
long wait the card removes.

Alternative rejected: a channel/observable of index progress. The card needs one number at one
moment, not a stream; a lock and two integers is the plain-code version.

### D3 — the cap is a setting read once per tool composition

`tools.semanticSearch.maxChunks` (integer, default 2_000, user scope like the rest of `tools.*`) is
parsed into `ToolsSettings.SemanticSearch.MaxChunks` and passed to `SemanticIndex`'s constructor.
Markdown keeps the constant 20_000: the card asks for the code cap, and the prose budget has its own
reason (the docs are what prose questions are asked against). `SemanticSearchResult.IndexCapped`
already exists; the render gains the setting's name, so the marker reads
`[index capped at N chunks (tools.semanticSearch.maxChunks); part of the workspace is not indexed]`.

Alternative rejected: a single cap for both kinds. It would change the Markdown spec decision and
make the docs budget depend on a code setting.

### D4 — the commands read the cache, they do not build it

`lunate index status` resolves the workspace exactly as a session does (`new Workspace(cwd)`), takes
the cache directory (`<store>/cache/semantic-index`) and the workspace's filename prefix, and reads
each matching cache file's `Model`, `InputTokenLimit` and chunk count through the same reader the
index owns. It never resolves a profile and never embeds, so it works without a credential.
`lunate index clear` deletes exactly the prefix-matching files. Both call
`LunateHome.StoreOutsideWorkspace` first, mirroring `lunate cache prune`, so a `LUNATE_HOME` inside
the workspace is refused instead of deleted.

Alternative rejected: resolving `usages.embeddings` in the command to find one model's cache. It
needs a credential and hides the caches of a model the user switched away from.

### Component view

```mermaid
flowchart LR
    subgraph Frontends[Lunate.Coding frontends]
        Interactive[InteractiveSession]
        Print[PrintMode]
        Acp[AcpMode]
        Index[IndexCommand<br/>status | clear]
    end
    subgraph Harness[HarnessFactory]
        Tools[CreateTools]
        Warm[WarmSemanticIndex]
    end
    subgraph Search[Lunate.Coding.Search]
        Tool[SemanticSearchTool]
        Sem[SemanticIndex]
    end
    Settings[(settings.json<br/>tools.semanticSearch.maxChunks)]
    Cache[(state root<br/>cache/semantic-index)]
    Provider[embeddings provider]

    Interactive --> Tools
    Print --> Tools
    Acp --> Tools
    Tools --> Tool
    Interactive --> Warm
    Print --> Warm
    Acp --> Warm
    Warm --> Tool
    Tool --> Sem
    Settings --> Tools
    Sem --> Cache
    Sem --> Provider
    Index --> Cache
```

## Risks / Trade-offs

- [A workspace that is expensive to embed now spends that cost when a session starts, even if the
  user never searches] -> The card asks for exactly that; `tools.semanticSearch.maxChunks` bounds it,
  and the tool is still off by default. The warm-up is silent and never blocks composition.
- [A search during the warm-up ranks a partial index and could mislead the model] -> The progress
  line states the numbers and that results cover only what is ready, and the tool text already tells
  the model `grep` works for exact strings.
- [The warm-up's embeddings are not charged to a run, so `/cost` under-reports the session's
  embedding spend] -> Accepted for this card: there is no run at composition. The visibility the card
  asks for is the upload statement and the cap; run-charged usage is unchanged.
- [A warm-up failure is silent until the next search] -> The next search rebuilds synchronously and
  reports the provider's reason with the existing error text; a failed warm-up leaves the previous
  cache usable.
- [`index clear` racing a live session's warm-up] -> The running session's in-memory index keeps
  serving and re-saves its cache on the next flush, exactly as deleting the cache directory today
  does; the command's contract is the files on disk at the time it runs.
