# ADR-0047: The semantic index warms at session start and reports its own progress

- Status: accepted — 2026-12-02 (records the decision on #1103, from #1028's design and #1060/#1089)
- Date: 2026-12-02
- Refs: #1103 (this decision), #1028 (the measured benefit), #1060, #1089

## Context

The archived `semantic-search` change put the whole index build on the first search and stated that
it must never happen at startup, so a run that never searches would pay nothing. That decision
assumed the tool's benefit was worth waiting for. #1028's design plus #1060/#1089 measured it as
real but small, which changes the question: a user who enables the tool should not spend the walk
and the embedding of the whole workspace at the moment they first ask a question, and should be able
to see what the index covers and what it left out.

Two further facts come with that. Enabling the tool uploads the workspace's file text to the
embeddings provider, and the code chunk cap (2,000 chunks) is invisible to every user and every
model. Both are costs and bounds of the feature rather than constants nobody can see.

## Decision

1. **The index warms in the background at session start, not on the first search.** Every frontend
   (interactive, print, ACP) starts the warm-up once, right after it composes its main tool registry;
   child-workspace compositions and tools built in tests do not. There is no file watcher: the
   warm-up is one build, and a later search still walks the workspace and re-embeds changed chunks,
   so an edit made during a session is indexed by the next search.
2. **A search never waits for the warm-up.** While it runs, a search ranks the chunks already
   embedded (cache hits plus completed batches) and states how far the index has got — embedded of
   discovered. Composition and the search both stay responsive; a partial answer with its progress
   is better than a long silence.
3. **A failed warm-up is silent and retried by the next search.** It leaves the previous cache
   usable; the next search rebuilds synchronously, where the existing error path names the model,
   the profile and the provider's reason. Nothing fails twice without being reported.
4. **The code chunk cap is a user-scoped tool setting, and hitting it is stated.** It has to be
   visible and tunable rather than a constant, so it joins `tools.*` beside `tools.extra`; a capped
   result says the index is incomplete and names the setting. The Markdown budget stays its own
   constant, because the prose index answers a different question.
5. **The cache is inspectable and clearable from the command line.** `lunate index status` and
   `lunate index clear` operate on exactly the current workspace's cache files under the state
   root, without resolving a profile or sending an embeddings request, so a user can see what the
   warm-up built and delete it without a credential.

## Consequences

- A session that enables `semantic_search` spends its embeddings before the user types anything. The
  setting bounds that spend, the tool stays off by default, and the documentation states the upload,
  so the cost is chosen rather than discovered.
- A search during the warm-up returns fewer hits than a later one. The progress line makes that
  visible, and the tool description already points at `grep` for an exact string.
- The warm-up's embeddings are not charged to a run: at composition there is no run to attribute
  them to. `/cost` therefore under-reports a session's embedding spend by the warm-up's share; a
  later change that wants that number needs a session-level usage sink, not another session entry.
- `lunate index clear` racing a live session does not break it: the session keeps serving its
  in-memory index and re-saves the cache on its next flush, exactly as deleting the cache directory
  did before this decision.
- The index lifecycle now lives in this ADR rather than in the archived change's design, which is a
  record of what was true when it was written and is not edited.
