## RENAMED Requirements

- FROM: `### Requirement: Three arms on one question set`
- TO: `### Requirement: The arms on one question set`

## MODIFIED Requirements

### Requirement: The arms on one question set

The repository SHALL provide one harness at `scripts/eval/doc_search.py` and one run definition at
`eval/doc-search/run.json`. The definition SHALL name the same budget model on every arm, and SHALL
name the three arms the comparison needs: `tool-off` (`semantic_search` disabled, no prepared home,
no hint), `tool-on` (enabled through a prepared home whose `tools.extra` names the tool and whose
`usages.embeddings` binds the embeddings model) and `tool-on-hint` (the same prepared home plus an
explicit prompt hint to locate the answer with `semantic_search` first). The definition MAY also
name a fourth arm, `tool-off-grep-hint`: the `tool-off` configuration plus a prompt hint of the same
kind that points at `grep` and `find`. No arm id outside those four SHALL be accepted, so a
three-arm definition stays valid unchanged. The two on arms SHALL name the embeddings model and the
credential variable its profile uses; a hint arm SHALL carry its hint text as data. The definition
SHALL record the question-set path and exactly one cost cap in US dollars. Every arm SHALL run every
question of the set, so the arms differ in their configuration, never in their sample.

A hint SHALL name exactly one locator: `semantic_search`, or `grep`/`find`. Whether an arm may carry
a hint SHALL follow from what the hint points at, not from the arm's tool state: an off arm MAY carry
a grep hint, because `grep` and `find` are always available to it; an off arm SHALL NOT carry a hint
that points at `semantic_search`, because that arm does not offer the tool; and an arm whose role
carries no hint SHALL NOT carry one. The off arms SHALL carry no prepared home and SHALL run no
semantic-search preflight. The loader SHALL refuse a definition that names a missing required arm,
an arm outside the four, a duplicate id, an on arm without an embeddings model, an off arm with one,
a hint that names neither locator or more than one, a hint whose locator its arm does not offer, a
hint arm without hint text, or no positive cap.

#### Scenario: The arms differ only in the tool and the hint

- **GIVEN** the committed run definition
- **WHEN** the loader reads it
- **THEN** every arm names the same chat model and credential, both off arms name no embeddings
  model and both on arms name the same one, and only the two hint arms carry hint text

#### Scenario: The grep hint on an off arm is accepted and recorded

- **GIVEN** a definition that names the fourth arm `tool-off-grep-hint` with a hint pointing at
  `grep`
- **WHEN** the loader reads it and the run writes its summary
- **THEN** the arm is accepted, it runs with `semantic_search` off and no prepared home, and the
  summary records its hint and the `grep` locator beside the arm and in every question row

#### Scenario: The three-arm definition still validates

- **GIVEN** a definition that names only `tool-off`, `tool-on` and `tool-on-hint`
- **WHEN** the loader reads it
- **THEN** it is accepted unchanged, with no fourth arm required

#### Scenario: The hint reaches the prompt

- **GIVEN** a hint arm
- **WHEN** the harness runs a question
- **THEN** the prompt handed to Lunate carries the arm's hint text before the question

#### Scenario: A malformed arm is refused

- **GIVEN** a definition with two arms, an arm outside the four, or an on arm without an embeddings
  model
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and starts no question

#### Scenario: A hint that names no locator is refused

- **GIVEN** a hint arm whose hint names neither `semantic_search` nor `grep`/`find`, or names both
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and the locator its hint must name, and starts no
  question

#### Scenario: An off arm's semantic hint is refused

- **GIVEN** an off arm carrying a hint that points at `semantic_search`
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and the tool that arm does not offer, and starts no
  question

### Requirement: Per-instance and per-arm measurements

A run's summary SHALL record, for every question and every arm, the arm's id, its hint text and the
locator that hint names, whether the answer's expected file and section were found, the step count,
the input and output token counts, the spend in US dollars and the number of `semantic_search`
calls. A step SHALL be a chat-model `usage_updated` record; a `semantic_search` call SHALL be a
`tool_call_start` event naming the tool, so a tool call never becomes a step, and an arm without the
tool SHALL record zero calls rather than an unknown value. The expected file and section SHALL be
counted as found only when the run's final answer names both. For every arm the summary SHALL record
its id, its hint text and the locator the hint names, its resolved count, its spend, its steps, its
summed input and output tokens, its summed search calls and its cost per resolved question, and the
rendered summary SHALL show those numbers and the locator. Numbers SHALL be formatted with invariant
culture on paper and as JSON numbers in the summary. A run that reaches the cap SHALL stop starting
new questions and record the spend and the limit stop rather than an agent failure.

#### Scenario: A right answer is a found file and section

- **GIVEN** an answer that names the expected file and heading
- **WHEN** the harness records the question
- **THEN** the row records the question as resolved, and an answer missing either one is unresolved

#### Scenario: The off arm records no search calls

- **GIVEN** the `tool-off` arm and the `tool-off-grep-hint` arm
- **WHEN** the summary is written
- **THEN** every question row and both arm reports record zero `semantic_search` calls

#### Scenario: The rows of all arms pair up in one summary

- **GIVEN** a completed run of a definition that names all four arms
- **WHEN** a reader opens the summary
- **THEN** every question row carries its arm id, its hint text and the locator, so one question's
  four rows read side by side

#### Scenario: The cap stops the run

- **GIVEN** a run whose next question would spend past the cap
- **WHEN** the cap is reached
- **THEN** the summary records the spend, the cap stop and the questions not started

### Requirement: Results travel with their configuration

A run SHALL write its summary to `eval/doc-search/runs/<run-id>/summary.json` and `summary.md`, and
the summary SHALL name the run id, the question set, every arm entry that ran (model ids, embeddings
model, hint text, the locator the hint names and prepared home) and the cap that produced the
numbers. The harness SHALL write the per-question artifacts its evidence needs under the same run
directory and SHALL refuse to start a run whose credential variables are not set, naming each
missing variable before any model request.

#### Scenario: A run without credentials refuses to start

- **GIVEN** a harness invocation whose arm credentials are not in the environment
- **WHEN** the harness starts
- **THEN** it exits nonzero, names each missing credential variable and starts no question

#### Scenario: The summary carries the definition

- **GIVEN** a completed run
- **WHEN** a reader opens the committed summary
- **THEN** it names the run's arms, model ids, embeddings model, hint text, hint locators, question
  set and cap beside the numbers it reports
