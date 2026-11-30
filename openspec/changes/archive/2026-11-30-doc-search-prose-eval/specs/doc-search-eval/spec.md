# doc-search-eval — the prose question set and the three-arm harness

## Purpose

Decide whether `semantic_search` helps on prose: questions whose answers are a requirement in
`openspec/specs/`, a decision in `adr/` or a section of `docs/`. The set is fixed data, the three
arms are fixed data, and every number a run records travels with the configuration that produced
it.

## ADDED Requirements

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
