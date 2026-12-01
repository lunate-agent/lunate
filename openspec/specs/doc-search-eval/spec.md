# doc-search-eval Specification

## Purpose
Decide whether `semantic_search` helps on prose: questions whose answers are a requirement in
`openspec/specs/`, a decision in `adr/` or a section of `docs/`. The set is fixed data, the three
arms are fixed data, and every number a run records travels with the configuration that produced
it.

## Requirements

### Requirement: The prose question set

The repository SHALL commit `eval/doc-search/questions.json`: 20 to 30 questions whose answer lives
in `openspec/specs/`, `adr/` or `docs/`. Each entry SHALL carry a unique `id`, the `question` text,
the repository-relative `file` holding the answer and the `section` heading of the section that
answers it. The question SHALL be phrased differently from the section's own wording: its text SHALL
NOT contain the section heading verbatim and SHALL NOT equal the heading. A test SHALL assert the
set's shape: its size, unique ids, and that every named file exists and contains a heading whose
text is the named section.

#### Scenario: A question names a file and section that exist

- **GIVEN** the committed question set
- **WHEN** the shape test reads an entry
- **THEN** the entry's file exists in the repository and contains an ATX heading with exactly the
  entry's section text

#### Scenario: A paraphrased question is refused when it copies its heading

- **GIVEN** the committed question set
- **WHEN** the shape test compares a question with its section heading
- **THEN** the heading is not a verbatim substring of the question and the two are not equal

### Requirement: Three arms on one question set

The repository SHALL provide one harness at `scripts/eval/doc_search.py` and one run definition at
`eval/doc-search/run.json`. The definition SHALL name exactly three arms on the same budget model:
`tool-off` (`semantic_search` disabled, no prepared home), `tool-on` (enabled through a prepared
home whose `tools.extra` names the tool and whose `usages.embeddings` binds the embeddings model)
and `tool-on-hint` (the same prepared home plus an explicit prompt hint to locate the answer with
`semantic_search` first). The two on arms SHALL name the embeddings model and the credential
variable its profile uses; the hint arm SHALL carry its hint text as data. The definition SHALL
record the question-set path and exactly one cost cap in US dollars. Every arm SHALL run every
question of the set, so the arms differ in their configuration, never in their sample. The loader
SHALL refuse a definition that names a missing arm, a duplicate id, an on arm without an embeddings
model, an off arm with one, or no positive cap.

#### Scenario: The arms differ only in the tool and the hint

- **GIVEN** the committed run definition
- **WHEN** the loader reads it
- **THEN** all three arms name the same chat model and credential, the off arm names no
  embeddings model and no hint, both on arms name the same embeddings model, and only the hint arm
  carries hint text

#### Scenario: The hint reaches the prompt

- **GIVEN** the `tool-on-hint` arm
- **WHEN** the harness runs a question
- **THEN** the prompt handed to Lunate carries the arm's hint text before the question

#### Scenario: A malformed arm is refused

- **GIVEN** a definition with two arms, or an on arm without an embeddings model
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and starts no question

### Requirement: Per-instance and per-arm measurements

A run's summary SHALL record, for every question and every arm, whether the answer's expected file
and section were found, the step count, the input and output token counts, the spend in US dollars
and the number of `semantic_search` calls. A step SHALL be a chat-model `usage_updated` record; a
`semantic_search` call SHALL be a `tool_call_start` event naming the tool, so a tool call never
becomes a step, and an arm without the tool SHALL record zero calls rather than an unknown value.
The expected file and section SHALL be counted as found only when the run's final answer names both.
For every arm the summary SHALL record its id, its resolved count, its spend, its steps, its summed
input and output tokens, its summed search calls and its cost per resolved question, and the
rendered summary SHALL show those numbers. Numbers SHALL be formatted with invariant culture on
paper and as JSON numbers in the summary. A run that reaches the cap SHALL stop starting new
questions and record the spend and the limit stop rather than an agent failure.

#### Scenario: A right answer is a found file and section

- **GIVEN** an answer that names the expected file and heading
- **WHEN** the harness records the question
- **THEN** the row records the question as resolved, and an answer missing either one is unresolved

#### Scenario: The off arm records no search calls

- **GIVEN** the `tool-off` arm
- **WHEN** the summary is written
- **THEN** every question row and the arm report zero `semantic_search` calls

#### Scenario: The cap stops the run

- **GIVEN** a run whose next question would spend past the cap
- **WHEN** the cap is reached
- **THEN** the summary records the spend, the cap stop and the questions not started

### Requirement: Results travel with their configuration

A run SHALL write its summary to `eval/doc-search/runs/<run-id>/summary.json` and `summary.md`, and
the summary SHALL name the run id, the question set, the three arm entries (model ids, embeddings
model, hint, prepared home) and the cap that produced the numbers. The harness SHALL write the per-question
artifacts its evidence needs under the same run directory and SHALL refuse to start a run
whose credential variables are not set, naming each missing variable before any model request.

#### Scenario: A run without credentials refuses to start

- **GIVEN** a harness invocation whose arm credentials are not in the environment
- **WHEN** the harness starts
- **THEN** it exits nonzero, names each missing credential variable and starts no question

#### Scenario: The summary carries the definition

- **GIVEN** a completed run
- **WHEN** a reader opens the committed summary
- **THEN** it names the run's arms, model ids, embeddings model, hint, question set and cap beside
  the numbers it reports

### Requirement: The on home resolves and is preflighted

The doc-search harness's prepared home for a `semanticSearch: "on"` arm SHALL derive the provider
entry's family URLs from the repository's provider preset, including the default `openai-chat` URL
when the preset declares it only through `baseUrl` beside another family. When the pinned embeddings
model is not in the embedded catalog, the home SHALL carry a schema-2 user `models.json` overlay that
declares it under the preset's provider with its wire id, `openai-chat` family and embeddings
capability. A generated on home SHALL resolve an `EmbeddingsBinding` through the product's own
resolution.

Before the first question of an on arm, the harness SHALL run three preflight checks with that arm's
prepared home and SHALL start no question unless all three pass. First, a plain-print session SHALL
prove that the home binds its embeddings profile, recognised by the absence of the product's startup
refusal: an enabled `semantic_search` whose `usages.embeddings` cannot bind fails the startup with
`semantic_search is enabled in 'tools.extra' but ...` and a nonzero exit, so either that line or that
exit fails this check with the line as the reason. A session that ends by its own run limit still
passes this check because the tool set was composed before the limit. Second, the harness SHALL
inspect the first session's composed tool list and require `semantic_search` to be present. Third, the
harness SHALL issue one real `semantic_search` call in this repository through the JSON print path and
require at least one hit.

The preflight sessions SHALL pass no tool-selection launch flag: the composed list they inspect and
the tool they may call SHALL be the prepared home's own composition, the same one the questions run
with. A `--extra-tools` launch flag replaces the home's `tools.extra` list, so a probe that named the
tool there would report it as offered even when the home does not enable it.

A startup that neither refuses nor leaves the tool out of the composed list SHALL NOT be enough to
continue. When the tool is absent from the composed list, when the session makes no `semantic_search`
call, when the call returns an error (including an `HTTP 400` embeddings failure), or when the call
returns an empty result set, the harness SHALL exit nonzero, name the arm and the failure reason, and
start no question. An error or empty result SHALL be reported with the call's own output, not a
generic preflight message. The preflight is not a question row and its tokens do not enter the
summary. The off arm SHALL run no preflight.

#### Scenario: The on arm's provider entry carries the preset's chat URL

- **GIVEN** the pinned on arm over OpenRouter
- **WHEN** the harness writes its prepared home
- **THEN** the entry's `baseUrls` carries `openai-chat` from the preset's `baseUrl`, and the model
  overlay and provider entry together resolve the embeddings profile

#### Scenario: A not-offered on arm fails before the first question

- **GIVEN** an on arm whose home cannot bind its embeddings profile
- **WHEN** the preflight session refuses the startup with the product's
  `semantic_search is enabled in 'tools.extra' but ...` line
- **THEN** the harness exits nonzero, names the arm and that line, and no question's artifacts or row
  are written

#### Scenario: A tool list without semantic_search fails before the first question

- **GIVEN** an on arm whose first session composes successfully but does not list `semantic_search`
- **WHEN** the preflight inspects the composed tool list
- **THEN** the harness exits nonzero, names the arm and the tool list, and writes no question row

#### Scenario: A home that does not enable the tool is not masked by the probe

- **GIVEN** an on arm whose prepared home binds its embeddings profile but does not name the tool in
  `tools.extra`
- **WHEN** the preflight composes its sessions from that home with no tool-selection launch flag
- **THEN** the composed tool list does not carry `semantic_search` and the harness exits nonzero
  before the first question

#### Scenario: A bound on arm passes the preflight

- **GIVEN** an on arm whose generated home resolves its embeddings profile
- **WHEN** the first session lists `semantic_search` and a real call returns at least one hit
- **THEN** the harness runs every question on that arm with the same prepared home

#### Scenario: A search error stops the run with its own message

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns an error such as an embeddings `HTTP 400`
- **THEN** the harness exits nonzero, reports the call's own error, and starts no question

#### Scenario: An empty search result is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns no hit
- **THEN** the harness exits nonzero, reports the empty result, and starts no question

#### Scenario: A probe that never calls the tool is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` but does not call it
- **WHEN** the preflight inspects the probe trajectory
- **THEN** the harness exits nonzero and starts no question, because a real search was not demonstrated

#### Scenario: The off arm needs no preflight

- **GIVEN** the `tool-off` arm, which carries no prepared home
- **WHEN** the harness starts the run
- **THEN** it runs no semantic-search preflight for that arm
