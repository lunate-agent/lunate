## 1. Markdown chunking in the index

- [x] 1.1 `SemanticIndex.ChunksOf` splits a `.md` file at ATX headings of level 1–3, keeping a requirement and its deeper scenario headings in one chunk, tracking fenced code blocks so a `#` line inside a fence starts no section, and keeping the preamble as its own chunk.
- [x] 1.2 The walk keeps two budgets — `MaxChunks = 2,000` for other files, `MaxMarkdownChunks = 20,000` for `.md` — skips a file whose budget is exhausted without stopping the walk, and still reports the cap when it is reached.
- [x] 1.3 `SemanticIndexTests` covers section chunking (a 60-line requirement with `#### Scenario:` blocks is one chunk), a heading inside a fence, and Markdown beyond the 2,000-code/2,000-Markdown boundary.
- [x] 1.4 A heading indented by up to three spaces starts its own section, and a `#` line indented by four stays content — the review's finding on `MarkdownSections.HeadingLevel`; `SemanticIndexTests` covers both.

## 2. The question set

- [x] 2.1 `eval/doc-search/questions.json` holds 25 questions across `openspec/specs/`, `adr/` and `docs/`, each with a unique id, a paraphrased question, the repository-relative file and the section heading that answers it.
- [x] 2.2 `tests/scripts/test_doc_search.py` asserts the set's shape: 20–30 entries, unique ids, every file exists, every file contains the named ATX heading, and no question copies its heading verbatim.

## 3. The three-arm harness

- [x] 3.1 `eval/doc-search/run.json` names the three arms (`tool-off`, `tool-on`, `tool-on-hint`) on the budget model, the embeddings model and credentials, the hint text, the question set and one US$2.00 cap.
- [x] 3.2 `scripts/eval/doc_search.py` loads and validates the definition, refuses a missing credential before any model request, and runs every arm over every question with `lunate -p --json --yolo`.
- [x] 3.3 The on arms run against a generated `LUNATE_HOME` with `tools.extra` and `usages.embeddings`; the off arm runs without a home; the hint arm prefixes its hint to the prompt.
- [x] 3.4 Each question row records the found file/section, steps, input and output tokens, spend, `semantic_search` calls, seconds and exit code; each arm records its totals and its cost per resolved question; the summary embeds the run's arms and cap.
- [x] 3.5 The harness stops starting questions at the cap and records the spend and the limit stop.
- [x] 3.6 `eval/doc-search/runs/.gitignore` keeps a run's index cache and per-question trajectories out of git while the summary and its evidence are committed deliberately.

## 4. Harness tests

- [x] 4.1 A fake Lunate binary drives the three arms on a fixture question set, and the test asserts each arm's hint/no-hint and prepared-home difference.
- [x] 4.2 Tests assert the scoring (file and section both required), the per-arm search-call count (zero for the off arm), steps/tokens/spend rows and the cap stop.
- [x] 4.3 A test asserts the definition loader's refusals: missing arm, duplicate id, on arm without embeddings, off arm with embeddings, no positive cap.

## 5. Documentation and verification

- [x] 5.1 `eval/README.md` documents the question set, the three arms and the command.
- [x] 5.2 `docs/dev/eval/doc-search.md` records the index fixes, the question set, the arms and the measurement fields, and states that the numbers come from a run on a credentialed host.
- [x] 5.3 Run `python3 tests/scripts/test_doc_search.py`, the `SemanticIndexTests` filter, `dotnet csharpier check .`, `scripts/docs-check --check` and `openspec validate doc-search-prose-eval --type change --strict`.
