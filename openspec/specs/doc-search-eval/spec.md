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

### Requirement: The arms on one question set

The repository SHALL provide one harness at `scripts/eval/doc_search.py` and one run definition at
`eval/doc-search/run.json`. A definition SHALL be one of two kinds: the semantic comparison
specified by this requirement, or the print-overlay pair specified by "The print-overlay pair".

The semantic comparison SHALL name the same budget model on every arm, and SHALL name the three arms
the comparison needs: `tool-off` (`semantic_search` disabled, no prepared home, no hint), `tool-on`
(enabled through a prepared home whose `tools.extra` names the tool and whose `usages.embeddings`
binds the embeddings model) and `tool-on-hint` (the same prepared home plus an explicit prompt hint
to locate the answer with `semantic_search` first). The definition MAY also name a fourth arm,
`tool-off-grep-hint`: the `tool-off` configuration plus a prompt hint of the same kind that points at
`grep` and `find`. The definition MAY also name a fifth arm, `tool-off-small-class`:
`semantic_search` disabled, no hint, and a prepared home that sets the chat profile's `promptClass`
to `small`, so the locator instruction travels in the product's composed prompt instead of in the
question. No arm id outside those five in a semantic comparison, or outside `base` and `overlay` in
a print-overlay pair, SHALL be accepted, so a three-arm or four-arm definition stays valid
unchanged. The two on arms SHALL name the embeddings model and the credential variable its profile
uses; a hint arm SHALL carry its hint text as data; the class arm SHALL carry the prompt class it
runs with as data. The definition SHALL record the question-set path and exactly one cost cap in US
dollars. Every arm SHALL run every question of the set, so the arms differ in their configuration,
never in their sample.

A hint SHALL name exactly one locator: `semantic_search`, or `grep`/`find`. Whether an arm may carry
a hint SHALL follow from what the hint points at, not from the arm's tool state: an off arm MAY carry
a grep hint, because `grep` and `find` are always available to it; an off arm SHALL NOT carry a hint
that points at `semantic_search`, because that arm does not offer the tool; and an arm whose role
carries no hint SHALL NOT carry one. The off arms SHALL carry no semantic-search configuration and
SHALL run no semantic-search preflight: the two plain off arms carry no prepared home at all, and the
class arm's home SHALL carry the chat profile's `promptClass` and SHALL NOT name `tools.extra` or
`usages.embeddings`. The loader SHALL refuse a definition that names a missing required arm, an arm
outside its kind's arms, a duplicate id, an on arm without an embeddings model, an off arm with one,
a hint that names neither locator or more than one, a hint whose locator its arm does not offer, a
hint arm without hint text, a class arm without its class or with a class outside `frontier`,
`standard` and `small`, or no positive cap.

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

When the third check's session fails with a transport failure — the request never reached the
embeddings endpoint, as the product reports `An error occurred while sending the request.` or names a
dropped connection, a refused connection, a name-resolution failure, a TLS handshake failure or a
client timeout — the harness SHALL run that one check once more after a short backoff before it stops
the run. A failure that is not a transport failure SHALL stop the run without a retry: the startup
refusal, a provider or model rejection, an input-length or chunk-limit `HTTP 400`, a missing tool, a
probe that makes no call and an empty result set are each decided on their own attempt. The harness
SHALL write every search attempt's trajectory and log under the preflight directory, beside the
decisive attempt, and an attempts record that names for each attempt whether it was a transport
failure, its exit code, its own output and the backoff that followed it, so a run that needed the
retry reads differently from one that did not. A stop caused by the search check SHALL name the arm,
the attempt that failed out of the attempts made, and that attempt's own output; when an earlier
attempt failed, the message SHALL report its reason too. A retry that returns at least one hit SHALL
continue the arm and SHALL print one line saying the preflight needed the retry.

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

#### Scenario: A transport failure is retried once and both attempts are recorded

- **GIVEN** an on arm whose first real search fails with a transport error such as
  `An error occurred while sending the request.`
- **WHEN** the harness runs the search check again after a short backoff and the second call returns
  at least one hit
- **THEN** the harness continues the arm, prints that the preflight needed the retry, and the
  preflight directory carries both attempts' trajectories, logs and an attempts record

#### Scenario: A transport failure on both attempts stops the run with both attempts

- **GIVEN** an on arm whose real search fails with a transport error on the first attempt and again
  on the retry
- **WHEN** the harness stops the run
- **THEN** it exits nonzero, names the arm, both attempts and the retry's own output, writes no
  question row, and the attempts record carries both failures

#### Scenario: A non-transport failure is not retried

- **GIVEN** an on arm whose real search fails with an input-length or chunk-limit `HTTP 400`
- **WHEN** the search check decides the failure
- **THEN** the harness exits nonzero on that first attempt, names the arm and the call's own output,
  and makes no retry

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

### Requirement: The print-overlay pair

The doc-search definition SHALL accept a second kind beside the semantic comparison: the
print-overlay pair `base` and `overlay`, which measures the product's `-p` mode overlay against the
base it composes on. Both arms SHALL run `semanticSearch: "off"`, SHALL carry no hint, no
`promptClass` and no embeddings model, and SHALL name the same chat model and credential as each
other. The `base` arm SHALL run with no prepared home and SHALL NOT turn the row on. The `overlay`
arm SHALL carry `printOverlay: true` and SHALL run with a prepared home whose user settings file is
`{"schemaVersion": 2, "printOverlay": true}` and carries no other settings, the same home the
SWE-bench twin's `print_overlay_home_files` writes. Both arms SHALL pass the definition's chat model
as `--model`, because the home names no profile, and SHALL run no semantic-search preflight.

Every question row and every arm report SHALL record the `printOverlay` state, and the rendered
summary SHALL show it, so a `base`/`overlay` pair reads side by side.

The loader SHALL refuse a pair definition that names only one of the two arms, a `printOverlay` row
on an arm outside the pair, a `printOverlay: true` on the `base` arm, a non-boolean `printOverlay`,
or a definition that mixes the pair with a semantic arm. No arm id outside the seven arms SHALL be
accepted. The definition SHALL still name one chat model and one credential, so a paired set on two
models SHALL be expressed as two definitions, one per model, each naming the pair.

#### Scenario: The overlay arm's home is the row and the base arm has none

- **GIVEN** a definition naming the `base` and `overlay` arms on one model and one credential
- **WHEN** the harness prepares the arms' homes
- **THEN** `overlay`'s `settings.json` is `{"schemaVersion": 2, "printOverlay": true}`, `base` runs
  with no `LUNATE_HOME`, and both arms pass the definition's model as `--model`

#### Scenario: The pair validates and an unknown arm is still refused

- **GIVEN** a definition naming exactly `base` and `overlay`
- **WHEN** the loader reads it
- **THEN** it is accepted, while a definition naming an arm outside the seven is refused
  naming that arm

#### Scenario: A pair without its base is refused

- **GIVEN** a definition that names `overlay` and no `base` arm
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the missing arm and starts no question

#### Scenario: An overlay row outside the pair is refused

- **GIVEN** a definition that gives a semantic arm `printOverlay: true`
- **WHEN** the loader reads it
- **THEN** it stops with an error naming the arm and the `base`/`overlay` pair, and starts no
  question

#### Scenario: The two-model gate is two definitions

- **GIVEN** the gate's four arms over two chat models
- **WHEN** each model's `base`/`overlay` pair is loaded as its own definition
- **THEN** both definitions validate with one chat model each, and one definition naming both chat
  models is refused
