## ADDED Requirements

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

## MODIFIED Requirements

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
