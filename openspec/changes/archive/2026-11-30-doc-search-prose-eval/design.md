## Context

`semantic_search` embeds the workspace into a rebuildable cache (`src/Lunate.Coding/Search/
SemanticIndex.cs`) and ranks chunks against a query. The code comparison (#1028) measured it on
SWE-bench; this change measures it on prose, the case it was built for. Two index properties make
today's index unfair to prose: Markdown is cut into 40-line chunks, so a requirement separates from
its scenarios, and the whole repository is capped at 2,000 chunks in path order, which the
repository's own Markdown exceeds before `src/` is reached.

The eval needs a question set whose answers are known, three arms that differ only in the tool (and
one prompt hint), and a harness that records what happened. The run itself needs live provider
credentials, so it happens on a run host; the harness is tested with a fake Lunate binary, as the
SWE-bench adapter is tested with a fake Docker.

```
  eval/doc-search/questions.json  ──┐
  eval/doc-search/run.json        ──┤   three arms, one question set, one cap
                                    v
  scripts/eval/doc_search.py  ──>  lunate -p --json --yolo "<hint?><question>"
      │                              cwd = repository root
      │                              LUNATE_HOME = prepared home (on arms only)
      │                              OPENCODE_GO_API_KEY / OPENROUTER_API_KEY by name
      v
  eval/doc-search/runs/<run-id>/<arm>/<question>/{trajectory.jsonl, answer.txt, run.json}
  eval/doc-search/runs/<run-id>/summary.json + summary.md
      per instance: found file/section, steps, in/out tokens, spend, search calls
```

## Goals / Non-Goals

**Goals:**

- A Markdown chunk is a section: a requirement keeps its scenarios, and nothing splits it.
- The repository's 183 spec/ADR/guide Markdown files are indexed whole, without stealing the other
  files' chunk budget.
- A fixed 25-question set whose answers are real file/section pairs in this repository, phrased
  differently from the source.
- Three arms as data, so the model, embeddings model, hint and cap travel with the numbers.
- Measurements the keep/remove decision can use: found file/section, steps, input/output tokens,
  spend and `semantic_search` call count, per question and per arm.
- The harness's rules (arm shape, hint, scoring, cap stop, search-call counting) are tested offline.

**Non-Goals:**

- Running the three arms. That needs live credentials; the card's Maintainer steps run it after the
  merge and commit the results through their own card.
- Any change to the `semantic_search` tool contract, its settings or its events.
- A statistical test: 25 questions are a measurement, not a significance claim.
- Docker. The questions are about this repository, so the harness runs Lunate in the checkout; the
  product is the same binary either way.

## Decisions

### Markdown sections split at headings of level 1–3, not at every heading

A section starts at an ATX heading of level 1 to 3 and runs to the next such heading. A heading may
be indented by up to three spaces, the most Markdown allows; four spaces make the line an indented
code block, whose `#` starts nothing. Specs put
`### Requirement:` at level 3 and its `#### Scenario:` blocks at level 4, so a requirement and all
its scenarios are one chunk; ADR `## Decision` sections keep their `###` subsections; a guide's
`## Section` keeps its `###` subsections. Splitting at every heading would separate a requirement
from the scenarios that define its behaviour, which is exactly the split the card forbids.

Text before the first heading is its own chunk, and a heading-only section stays a chunk, so the
sections cover the document whole.

Fenced code blocks (` ``` ` or `~~~`) are tracked so a `#` comment line inside a fence starts no
section.

*Alternatives considered:* split at every heading (requirement loses its scenarios); split only at
level 1–2 (a whole spec's `## Requirements` becomes one chunk, far past the embeddings model's
input window); do not chunk Markdown at all (one giant chunk per document, same problem).

### Markdown gets its own chunk budget; the other files keep 2,000

Two counters: `MaxChunks = 2,000` for other files and `MaxMarkdownChunks = 20,000` for `.md`. The
repository's visible Markdown has about 8,800 level-1–3 headings, so 20,000 covers it with headroom,
and the number is a cap rather than "unlimited" so an unbounded workspace still has a bound. A file
whose own budget is exhausted is skipped and the walk continues, so Markdown pressure cannot hide
`src/`, and code pressure cannot hide the docs. `Capped` is reported as before.

*Alternatives considered:* drop the cap for Markdown entirely (no bound at all on a huge docs tree);
raise the one cap to 22,000 (the code then keeps its extra 20,000-chunk budget and a real workspace
pays for it, which this card does not ask for).

### The harness scores the final answer, not the trajectory

An instance is resolved when the run's final assistant text names the expected file and the
expected section heading. That is the user-visible outcome, it is independent of how the answer was
found (grep, read, or `semantic_search`), and it cannot be gamed by the tool under test. The
trajectory supplies steps, tokens, spend and the search-call count.

*Alternatives considered:* score the first tool result (that measures retrieval, not the answer);
score a `file:line` citation (models cite lines unreliably, which adds noise unrelated to the tool).

### The arms are data in `eval/doc-search/run.json`

Each arm names its id, its `semanticSearch` state, its prepared-home fields and, for the hint arm,
its hint text. The chat model, the embeddings model and their credential variables are named once
per arm, the cap once for the run, the question set once. The summary embeds the three arm entries
and the cap, so the numbers carry their configuration.

### The harness runs the checkout, not a container

The question set is about this repository, so the working directory is the repository root; the
index the tool builds is cached under the run's own `LUNATE_HOME`, which keeps a run's cache out of
the user's real state root and out of git. Credentials are forwarded by name only, exactly as the
SWE-bench adapter does.

## Risks / Trade-offs

- **A single 20,000-chunk Markdown budget still caps a much larger docs tree.** The result states
  the cap when it is reached, so a future repo outgrowing it is visible rather than silent.
- **A section larger than the embeddings model's input window.** The model truncates or refuses; the
  card forbids splitting a section, so this is a known trade-off. The repository's level-1–3
  sections are well inside it today.
- **Final-answer scoring misses a correct answer phrased without the heading text.** The prompt asks
  for the file and section explicitly, which makes the answer comparable across arms.
