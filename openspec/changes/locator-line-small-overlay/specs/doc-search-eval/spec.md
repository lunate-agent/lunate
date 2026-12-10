## MODIFIED Requirements

### Requirement: The arms on one question set

The repository SHALL provide one harness at `scripts/eval/doc_search.py` and one run definition at
`eval/doc-search/run.json`. The definition SHALL name the same budget model on every arm, and SHALL
name the three arms the comparison needs: `tool-off` (`semantic_search` disabled, no prepared home,
no hint), `tool-on` (enabled through a prepared home whose `tools.extra` names the tool and whose
`usages.embeddings` binds the embeddings model) and `tool-on-hint` (the same prepared home plus an
explicit prompt hint to locate the answer with `semantic_search` first). The definition MAY also
name a fourth arm, `tool-off-grep-hint`: the `tool-off` configuration plus a prompt hint of the same
kind that points at `grep` and `find`. The definition MAY also name a fifth arm,
`tool-off-small-class`: `semantic_search` disabled, no hint, and a prepared home that sets the chat
profile's `promptClass` to `small`, so the locator instruction travels in the product's composed
prompt instead of in the question. No arm id outside those five SHALL be accepted, so a three-arm or
four-arm definition stays valid unchanged. The two on arms SHALL name the embeddings model and the
credential variable its profile uses; a hint arm SHALL carry its hint text as data; the class arm
SHALL carry the prompt class it runs with as data. The definition SHALL record the question-set path
and exactly one cost cap in US dollars. Every arm SHALL run every question of the set, so the arms
differ in their configuration, never in their sample.

A hint SHALL name exactly one locator: `semantic_search`, or `grep`/`find`. Whether an arm may carry
a hint SHALL follow from what the hint points at, not from the arm's tool state: an off arm MAY carry
a grep hint, because `grep` and `find` are always available to it; an off arm SHALL NOT carry a hint
that points at `semantic_search`, because that arm does not offer the tool; and an arm whose role
carries no hint SHALL NOT carry one. The off arms SHALL carry no semantic-search configuration and
SHALL run no semantic-search preflight: the two plain off arms carry no prepared home at all, and the
class arm's home SHALL carry the chat profile's `promptClass` and SHALL NOT name `tools.extra` or
`usages.embeddings`. The loader SHALL refuse a definition that names a missing required arm, an arm
outside the five, a duplicate id, an on arm without an embeddings model, an off arm with one, a hint
that names neither locator or more than one, a hint whose locator its arm does not offer, a hint arm
without hint text, a class arm without its class or with a class outside `frontier`, `standard` and
`small`, or no positive cap.

#### Scenario: The arms differ only in the tool and the hint

- **GIVEN** the committed run definition
- **WHEN** the loader reads it
- **THEN** every arm names the same chat model and credential, the three off arms name no
  embeddings model and both on arms name the same one, only the two hint arms carry hint text, and
  only the class arm carries a prompt class

#### Scenario: The grep hint on an off arm is accepted and recorded

- **GIVEN** a definition that names the fourth arm `tool-off-grep-hint` with a hint pointing at
  `grep`
- **WHEN** the loader reads it and the run writes its summary
- **THEN** the arm is accepted, it runs with `semantic_search` off and no prepared home, and the
  summary records its hint and the `grep` locator beside the arm and in every question row

#### Scenario: The class arm's home carries the class and no tool

- **GIVEN** a definition that names the fifth arm `tool-off-small-class` with `promptClass` `small`
- **WHEN** the loader reads it and the harness writes that arm's prepared home
- **THEN** the home's chat profile names `small`, carries no `tools.extra` and no `usages.embeddings`,
  and the arm's questions run with no hint in the prompt text

#### Scenario: The three-arm definition still validates

- **GIVEN** a definition that names only `tool-off`, `tool-on` and `tool-on-hint`
- **WHEN** the loader reads it
- **THEN** it is accepted unchanged, with no fourth or fifth arm required

#### Scenario: The hint reaches the prompt

- **GIVEN** a hint arm
- **WHEN** the harness runs a question
- **THEN** the prompt handed to Lunate carries the arm's hint text before the question

#### Scenario: A malformed arm is refused

- **GIVEN** a definition with two arms, an arm outside the five, or an on arm without an embeddings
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

#### Scenario: A class arm without a class is refused

- **GIVEN** a definition that names `tool-off-small-class` with no `promptClass` or with `tiny`
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and the allowed classes, and starts no question

### Requirement: Per-instance and per-arm measurements

A run's summary SHALL record, for every question and every arm, the arm's id, its hint text and the
locator that hint names, the prompt class the arm ran with, whether the answer's expected file and
section were found, the step count, the input and output token counts, the spend in US dollars and
the number of `semantic_search` calls. A step SHALL be a chat-model `usage_updated` record; a
`semantic_search` call SHALL be a `tool_call_start` event naming the tool, so a tool call never
becomes a step, and an arm without the tool SHALL record zero calls rather than an unknown value. The
expected file and section SHALL be counted as found only when the run's final answer names both. For
every arm the summary SHALL record its id, its hint text and the locator the hint names, its prompt
class, its resolved count, its spend, its steps, its summed input and output tokens, its summed
search calls and its cost per resolved question, and the rendered summary SHALL show those numbers,
the locator and the class. Numbers SHALL be formatted with invariant culture on paper and as JSON
numbers in the summary. A run that reaches the cap SHALL stop starting new questions and record the
spend and the limit stop rather than an agent failure.

#### Scenario: A right answer is a found file and section

- **GIVEN** an answer that names the expected file and heading
- **WHEN** the harness records the question
- **THEN** the row records the question as resolved, and an answer missing either one is unresolved

#### Scenario: The off arm records no search calls

- **GIVEN** the `tool-off` arm and the `tool-off-grep-hint` arm
- **WHEN** the summary is written
- **THEN** every question row and both arm reports record zero `semantic_search` calls

#### Scenario: The rows of all arms pair up in one summary

- **GIVEN** a completed run of a definition that names all five arms
- **WHEN** a reader opens the summary
- **THEN** every question row carries its arm id, its hint text, the locator and its prompt class,
  so one question's rows read side by side

#### Scenario: The cap stops the run

- **GIVEN** a run whose next question would spend past the cap
- **WHEN** the cap is reached
- **THEN** the summary records the spend, the cap stop and the questions not started
