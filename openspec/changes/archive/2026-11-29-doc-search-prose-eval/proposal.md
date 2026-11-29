## Why

The five-instance code comparison (#1028) found `semantic_search` called zero times in every
"tool on" arm, and the 50-instance run on #860 decides the code case. The case the tool was built
for is still unmeasured: prose — a question whose answer is a requirement in
`openspec/specs/`, a decision in `adr/` or a section of `docs/` (183 Markdown files). The index
cannot answer it fairly today: Markdown is cut into fixed 40-line chunks that split a requirement
from its scenarios, and the repo's Markdown alone exceeds the 2,000-chunk cap, so later documents
are never indexed. #981's rule — a tool that improves nothing is removed again — needs a prose
measurement before the removal decision.

## What Changes

- **Markdown is chunked by heading, not by 40 lines.** Each section (its ATX heading and body up to
  the next heading of level 1–3) is one chunk, so a requirement keeps its scenarios and is never
  split; a fence line that starts with `#` is code, not a heading. The document's sections cover it
  whole, preamble included.
- **The chunk cap gets a separate Markdown budget.** The 2,000-chunk cap stays for other files;
  Markdown gets `MaxMarkdownChunks = 20,000`, which covers this repository's 183 doc/spec/ADR files
  and their headings with headroom. A file whose own budget is exhausted is skipped, not a stop for
  the rest of the walk.
- **A prose question set of 25 questions** in `eval/doc-search/questions.json`, each phrased
  differently from its source, each recording the expected repository-relative file and section
  heading. A test asserts every question names a file and section that exist and that the set has
  the card's size.
- **A three-arm harness** at `scripts/eval/doc_search.py` over that one set on the budget model:
  tool off, tool on, and tool on with an explicit "locate with `semantic_search` first" hint. The
  arms, model ids, credentials and one US$2.00 cap live in `eval/doc-search/run.json`, so the
  configuration travels with the numbers a run records.
- **Per-instance and per-arm measurements** in the run summary: right file/section found, steps,
  input and output tokens, spend, and the `semantic_search` call count. A test drives the harness
  with a fake Lunate binary, so the measurement rules are tested without credentials.
- `eval/README.md` and `docs/dev/eval/doc-search.md` document the set, the arms and the command.

## Capabilities

### New Capabilities

- `doc-search-eval`: the prose question set, the three-arm harness and the measurements it records
  on this repository's Markdown documentation.

### Modified Capabilities

- `semantic-search`: the workspace index chunks Markdown by heading (a section is never split) and
  caps Markdown separately from other files, so the repository's documentation is indexed whole.

## Impact

- `src/Lunate.Coding/Search/SemanticIndex.cs` — Markdown section chunking and the separate cap.
- `tests/Lunate.Coding.Tests/Search/SemanticIndexTests.cs` — chunking and cap tests.
- `eval/doc-search/` — the question set and the run definition.
- `scripts/eval/doc_search.py` — the harness; `tests/scripts/test_doc_search.py` — its tests.
- `eval/README.md`, `docs/dev/eval/doc-search.md`.
- No public API change, no new NuGet package, no session-format change. The three-arm run itself
  needs live provider credentials and therefore happens on the run host; this change delivers the
  index fixes, the question set, the harness and its tests.
