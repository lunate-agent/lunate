## MODIFIED Requirements

### Requirement: Published run definition

The repository SHALL record the published benchmark run as data, not as prose: a pinned subset of SWE-bench Verified instance ids in `eval/swebench/instances.txt`, the selection rule that produced it, and an arm list in `eval/swebench/run.json` whose every entry names the tool that runs the arm (`lunate` or `mini-swe-agent`), the arm's tier, its exact model id and its credential environment variable. Arm names SHALL be unique. A Lunate arm SHALL name `semanticSearch` as `on` or `off`; an `on` arm SHALL name the embeddings model and the credential variable its prepared home binds to `usages.embeddings`, and an `off` arm SHALL NOT name one. A Lunate arm MAY instead be a decision arm, named by its `main` model, its `decision` model, its `decisionLayer` value and a note, and each of those models SHALL name its credential variable. A Lunate arm MAY name a `framing`: a path, relative to the definition, to a committed prompt template whose text wraps the problem statement. A Lunate arm MAY name `tools`: the exact list of tool names to pass to the product's own `--tools` selection, which SHALL be non-empty and SHALL name each tool once. A Lunate arm MAY name `printOverlay`: a boolean that writes the product's `printOverlay` settings row into the arm's prepared home, `true` enabling the `-p` mode overlay and `false` or an absent field running without it; a `printOverlay` arm SHALL run as the only configuration of its home when the arm also names a semantic-search or decision home, the row SHALL join that home's settings. A `mini-swe-agent` arm SHALL NOT name a framing, a tool selection or `printOverlay`, because those are Lunate's launch prompt, Lunate's flag and Lunate's settings row. A run definition MAY name a `reference`: the line the run's comparison is read against, carrying its name and the resolved count, attempt count, step count and per-phase step counts that line published. The run definition SHALL record the dataset name and split, the per-instance timeout and the single cost cap for the run. The pinned definition SHALL name exactly three arms — the Lunate budget arm `framed` (the committed framing file, all tools), the Lunate budget arm `framed-minimal` (the same framing file, tools limited to `read`, `write`, `edit` and `bash`) and the Lunate budget arm `off-fresh` (no framing, no tool selection: the off arm's configuration, unchanged) — and its subset SHALL be the 100 unique instances at indices 0, 5, 10, …, 495 of the lexicographic order of the 500-instance Verified test split — containing every id of the previous 50-instance sample at indices 0, 10, …, 490 and every id of the 27 instances the #1154 runs compared — with the selection rule recorded beside the ids. Every arm SHALL run every instance of the pinned subset, so the arms differ in their configuration, never in their sample. Re-running the recorded commands with the recorded dataset SHALL select exactly the recorded instances and arms, and the summary of a run SHALL report each of that run's arms, with the framing, tool selection and `printOverlay` state beside its numbers.

#### Scenario: The subset is pinned and reproducible

- **GIVEN** the committed `eval/swebench/instances.txt` and `eval/swebench/run.json`
- **WHEN** the orchestrator reads them against the official Verified test split
- **THEN** it selects exactly the listed 100 unique instance ids, which are the ids at indices
  0, 5, 10, …, 495 of the recorded lexicographic order, includes every id of the previous
  50-instance sample and of the 27-instance #1154 sample, and it rejects an id the dataset does
  not contain

#### Scenario: Both models run the same subset

- **GIVEN** the pinned run definition
- **WHEN** the orchestrator runs the definition
- **THEN** every arm is invoked on every instance in the pinned subset, and the summary labels each
  arm's tier and exact model id beside the arm's name

#### Scenario: The comparison arms differ only in the tool

- **GIVEN** the two framed Lunate budget arms of the pinned definition
- **WHEN** the orchestrator prepares their configuration
- **THEN** both name the same model id, credential and framing file, `framed` names no `tools`
  selection and so runs the product's full set, and `framed-minimal` names exactly
  `read`, `write`, `edit` and `bash`

#### Scenario: The off-fresh arm is the unchanged off arm

- **GIVEN** the pinned definition's `off-fresh` arm and the off arm's recorded configuration
- **WHEN** the orchestrator prepares the arm
- **THEN** it names `semanticSearch: "off"`, no embeddings model, no framing and no tool selection,
  runs with no prepared home, and differs from the recorded off arm in its name and note only

#### Scenario: A print-overlay arm is the mode layer and nothing else

- **GIVEN** two Lunate arms on one model and one credential that differ only in `printOverlay`, one
  `true` and one absent
- **WHEN** the orchestrator prepares their configuration
- **THEN** the on arm's prepared home carries `printOverlay: true` and no other settings row, the off
  arm runs with no prepared home, both run the same instances, and the on arm's summary records
  `printOverlay: true` while the off arm's records `false`

#### Scenario: An arm with an unknown tool is refused

- **GIVEN** a run definition whose arm names a tool the harness does not run
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted tools, and starts no instance

#### Scenario: A framing or tool selection on a baseline arm is refused

- **GIVEN** a `mini-swe-agent` arm that names a framing file or a tool selection
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the Lunate-only field, and starts no instance

#### Scenario: A print overlay on a baseline arm is refused

- **GIVEN** a `mini-swe-agent` arm that names `printOverlay`
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the Lunate-only settings row, and starts no
  instance

#### Scenario: A non-boolean print overlay is refused

- **GIVEN** a Lunate arm whose `printOverlay` is not a boolean
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted values, and starts no instance

#### Scenario: A reference line with an unknown phase is refused

- **GIVEN** a run definition whose `reference` names a phase outside `explore`, `edit`, `verify` and
  `after-fix`, or a count that is not a non-negative integer
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the reference line and the accepted phases, and starts
  no instance

#### Scenario: An empty tool selection is refused

- **GIVEN** a Lunate arm whose `tools` list is empty or carries an empty name
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the non-empty tool list, and starts no
  instance

#### Scenario: An on arm without an embeddings model is refused

- **GIVEN** a Lunate arm that names `semanticSearch: "on"` and no embeddings model
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the missing embeddings model, and starts no
  instance

#### Scenario: A decision arm without both models is refused

- **GIVEN** a run definition whose `decision` arm lacks a `main` or a `decision` model, or names two
  decision arms
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the decision arm, and starts no instance

#### Scenario: The decision arm carries its configuration as data

- **GIVEN** a run definition whose arm names the `decision` tier, a `main` model, a `decision` model,
  `decisionLayer: "on"` and a note
- **WHEN** the orchestrator runs that arm
- **THEN** it invokes the adapter with the `main` model id, writes the arm's prepared home whose
  settings bind the decision profile to the decision model, forwards each model entry's credential
  variable by name, and records the arm in the summary under its two model ids

### Requirement: Per-phase report

The summary of a run SHALL report each arm's token lanes and split that arm's steps into the four
phases the `-p` overlay's workflow is measured on — `explore`, `edit`, `verify` and `after-fix` —
with each phase's step count and token lanes, and the four step counts SHALL add up to the arm's
step count. A step SHALL be one model call, and the phase split SHALL be read from the run's own
event stream rather than from a second model call or a live service: a step that issued `edit` or
`write` is `edit`, a step that ran a test command after the run's first edit is `verify`, the steps
before that first edit are `explore` — a test run there reproduces the issue rather than verifying
it — and the steps left after it are `after-fix`. An arm whose rows carry no such stream, or no
token lanes, SHALL report the phase split and the token lanes as unknown, never as zero.

A summary SHALL report the paired overlay gate when two of the run's arms share a model and a tier
and differ only in `printOverlay`: the on arm's and the off arm's resolved counts, the instances the
on arm resolved and the off arm did not (gains), the instances the off arm resolved and the on arm
did not (losses), and the pair's verdict against ADR-0048 decision 6 — at least three gains with no
more than one loss. Only the instances both arms ran SHALL be compared, and a pair with a short or
failed arm, or whose set holds an infrastructure failure, SHALL have no verdict rather than a
passing or a failing one; a set holding an infrastructure failure SHALL name its missing instances
instead of reporting a delta. When the definition names a `reference`, the summary SHALL print that
line's name and its resolved, attempt, step and per-phase step counts in the gate section beside
the arms, so the comparison is read against the reference line the card names rather than as if the
off arm were the base.

For each paired entry the summary SHALL also report the discordant counts (gained and lost over the
instances both arms ran) and a paired McNemar result over that same intersection. The result SHALL
be the two-sided exact binomial probability when the total discordant count is below 25, and the
continuity-corrected chi-square approximation with one degree of freedom when it is 25 or more; zero
discordant pairs SHALL give p = 1. When one arm ran fewer instances than the other, the statistic
SHALL use only the intersection and the report SHALL name the omitted instances. A pair refused
because its set holds an infrastructure failure SHALL report no McNemar result.

#### Scenario: The report splits each arm's steps and tokens by phase

- **GIVEN** a trajectory that reads, runs the failing test, edits and then verifies, and one that
  keeps reading after its edit
- **WHEN** the orchestrator summarizes the arm
- **THEN** each step lands in exactly one of `explore`, `edit`, `verify` and `after-fix`, the four
  step counts add up to the arm's `steps`, and the report prints the arm's token lanes and its
  per-phase steps and token lanes

#### Scenario: The gate counts gains and losses against the unframed arm

- **GIVEN** a run whose arms pair an overlay-on arm with the off arm of the same model and tier over
  the same instances
- **WHEN** the orchestrator renders the summary
- **THEN** the gate section names the model, both arms, their resolved counts, the instances gained
  and lost, and each pair's verdict, and the definition's `reference` line is printed beside them

#### Scenario: A short arm leaves the gate without a verdict

- **GIVEN** a paired on and off arm where one attempted fewer instances than the run's sample
- **WHEN** the orchestrator renders the summary
- **THEN** the pair's verdict is `incomplete` and the report says the gate has no verdict, never
  that it passed or failed

#### Scenario: The paired gate reports the discordant counts and McNemar result

- **GIVEN** a paired overlay-on and overlay-off arm with a small discordant table and another pair
  with a large discordant table over their shared instances
- **WHEN** the orchestrator computes the gate and renders the summary
- **THEN** each pair carries the gained and lost counts and its McNemar result — the exact binomial
  p-value for the small table and the chi-square p-value for the large one — in `summary.json` and
  beside the gate in `summary.md`

#### Scenario: A short arm's McNemar result uses only the intersection

- **GIVEN** a paired on and off arm where one ran fewer instances than the other
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the discordant counts and McNemar result use only the instances both arms ran, and the
  report names the omitted instances

#### Scenario: An arm without a token or phase stream reports them as unknown

- **GIVEN** a mini-swe-agent arm whose rows carry no token lanes and no step stream
- **WHEN** the orchestrator summarizes the arm
- **THEN** its token lanes and its phase split are reported as unknown, not as zero
