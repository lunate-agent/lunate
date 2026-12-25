## MODIFIED Requirements

### Requirement: Per-instance measurements and cost per resolved instance

The committed summary SHALL record, for every instance and every arm, the resolved verdict, the spend in US dollars, the step count, the wall time in seconds, the number of `semantic_search` calls the instance made, the framing it ran with and the tool selection it ran with — `none` for no framing and `all tools` for no tool selection, so an unrestricted arm reads as such rather than as an unrecorded one. It SHALL record for every arm its id, the sum of its instances' `semantic_search` calls, its framing and tool selection, and its `spendPerResolved` and `stepsPerResolved`. An agent step SHALL be a model call of the arm's chat model: a decision-model call SHALL be counted separately as a decision step and SHALL NOT inflate the step count the single-model arms report, so the arms compare like for like. A `semantic_search` call SHALL be a `tool_call_start` event of the trajectory that names the tool, so a tool call inside a step is measured without becoming a step, and an arm that never enables the tool records zero. The wall time SHALL come from the instance's own run record, not from the summary's total runtime.

`spendPerResolved` SHALL be the arm's spend divided by its resolved count, and `stepsPerResolved` SHALL be the arm's step count divided by that same resolved count. Both ratios SHALL be computed over the same instance set that produced the resolved count: a row classified as an infrastructure failure SHALL enter neither numerator nor denominator. Each ratio SHALL be reported as undefined when the arm resolved nothing, and `spendPerResolved` SHALL also be undefined when the arm's spend is unpriced. An undefined ratio SHALL be `null` in `summary.json` and rendered as `undefined` in `summary.md`, never as zero. A defined ratio SHALL be formatted with invariant decimal digits. The rendered summary SHALL show the arm id, the same four numbers per arm, the search call count, the framing, the tool selection, and both per-resolved ratios beside the arm's resolved count, spend and steps.

#### Scenario: A decision call is not an agent step

- **GIVEN** a decision-arm trajectory with four usage records, one of which names the arm's decision model
- **WHEN** the orchestrator reads that instance
- **THEN** the instance row records three agent steps and one decision step

#### Scenario: Wall time is the instance's own runtime

- **GIVEN** an instance whose run record starts at one timestamp and finishes at another
- **WHEN** the orchestrator writes the instance row
- **THEN** the row's seconds are that difference, and the arm's seconds are the sum of its instance rows

#### Scenario: The search call count is per instance and per arm

- **GIVEN** a trajectory with two `tool_call_start` events, one naming `semantic_search` and one
  naming `bash`
- **WHEN** the orchestrator reads that instance
- **THEN** the instance row records one `semantic_search` call, and the arm's total is the sum of
  its rows' counts

#### Scenario: An arm without the tool records no search calls

- **GIVEN** the Lunate budget arm with `semantic_search` off
- **WHEN** the orchestrator writes that arm's rows
- **THEN** every row and the arm report zero `semantic_search` calls rather than an unknown value

#### Scenario: Every row records the framing and the tool selection

- **GIVEN** a run of the pinned definition's `framed`, `framed-minimal` and `off-fresh` arms
- **WHEN** the orchestrator writes its summary
- **THEN** every instance row and every arm report carries the arm's framing and its tool selection,
  and the rendered summary shows both beside the arm's other numbers

#### Scenario: Cost per resolved instance is reported for every arm

- **GIVEN** an arm with spend, steps and at least one resolved instance
- **WHEN** the summary is written
- **THEN** the arm reports its spend divided by its resolved count as `spendPerResolved` and its
  steps divided by its resolved count as `stepsPerResolved`, and the rendered summary shows both
  numbers beside the arm's resolved count, spend and steps

#### Scenario: An arm with no resolved instance has no cost per resolve

- **GIVEN** an arm that resolved no instance
- **WHEN** the summary is written
- **THEN** its `spendPerResolved` and `stepsPerResolved` are `null` in `summary.json` rather than
  its totals or zero, and its row in `summary.md` renders both as `undefined`

#### Scenario: Infrastructure-failure rows do not enter the per-resolve ratios

- **GIVEN** an arm whose rows include resolved and unresolved instances and a zero-step instance
  classified as an infrastructure failure
- **WHEN** the summary is written
- **THEN** both ratios are derived from the non-infrastructure-failure rows' spend and step totals
  divided by the resolved count, so the zero-step instance enters neither numerator nor denominator,
  and the incomplete set keeps the gate's named missing instances and suppressed delta
