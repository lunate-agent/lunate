## ADDED Requirements

### Requirement: The M1 run definition declares all eight arms

The repository SHALL commit `eval/swebench/m1.json` as the M1 run definition over the fixed
100-instance sample in `eval/swebench/instances.txt`. It SHALL declare exactly eight arms: Lunate
base on `opencode-go/gpt-6-luna` and on the budget model `opencode-go/deepseek-v4.1-flash`, Lunate
with the `small`-class overlay on both models, `mini-swe-agent` on both models, and `freehand` on
both models. The two `small`-class arms SHALL select the overlay through `promptClass: "small"`;
the base Lunate arms SHALL NOT name a class. Both FreeHand arms SHALL name `tool: "freehand"` and
SHALL NOT repeat the FreeHand commit or version: the harness SHALL read them from the single pin
in `eval/swebench/freehand.json` (`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, v0.1.6). Every arm
SHALL read `instances.txt`, so the eight arms differ in configuration, never in sample.

#### Scenario: The definition declares exactly the eight arm and model pairs

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator loads the definition
- **THEN** it names exactly the eight `(arm, model)` pairs across
  `opencode-go/gpt-6-luna` and `opencode-go/deepseek-v4.1-flash`, with Lunate base, Lunate
  `small`-class, `mini-swe-agent` and `freehand` on each model

#### Scenario: Every arm reads the committed instance list

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator loads its subset
- **THEN** every arm runs the 100 unique ids in `eval/swebench/instances.txt`

#### Scenario: The small-class arms name the class and the base arms do not

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator inspects its Lunate arms
- **THEN** both `small`-class arms carry `promptClass: "small"`, both base arms carry none, and the
  pairs differ only in their class field and arm identity

#### Scenario: FreeHand keeps its version single-sourced from the pin

- **GIVEN** the committed `eval/swebench/m1.json` and `eval/swebench/freehand.json`
- **WHEN** the harness runs a FreeHand arm
- **THEN** the committed pin supplies commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` and version
  `v0.1.6`, and the M1 definition carries no duplicate commit or version

### Requirement: All arms of a definition resolve one shared limit set

A run definition's `limits` SHALL state the step ceiling (`maxSteps`), the per-instance cost cap
(`maxCostUsd`), the per-run wall limit (`maxTimeSeconds`) and the instance timeout
(`instanceTimeoutSeconds`), and the loader SHALL resolve those values for every arm of the
definition. Every arm SHALL resolve identical effective limits: the same step ceiling, the same
per-instance cost cap and the same instance timeout. The step ceiling SHALL reach each runner:
Lunate receives it as `--max-steps`, `mini-swe-agent` as its `agent.step_limit`, and FreeHand as
its effective `max_turns`. A FreeHand arm's effective `max_turns` SHALL equal the shared ceiling
whatever value the committed pin or upstream default carries, so a pin value such as 1000 cannot
leak into the comparison. The shared cost cap and timeout SHALL reach Lunate, `mini-swe-agent`
and FreeHand alike. Older definitions that keep the instance timeout at the top level or keep the
baseline `stepLimit`/`costLimitUsd` SHALL continue to load and resolve their existing limits.

#### Scenario: All eight arms resolve identical limits

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** each of its eight arms is resolved to effective limits
- **THEN** every arm has the same 50-step ceiling, the same per-instance cost cap and the same
  instance timeout

#### Scenario: FreeHand's effective max_turns is the shared ceiling

- **GIVEN** a FreeHand arm read through its committed pin, whose own `max_turns` is 1000
- **WHEN** the harness builds the arm's runtime config
- **THEN** its effective `max_turns` is the definition's 50-step ceiling, not 1000

#### Scenario: The shared step ceiling reaches every arm tool

- **GIVEN** a definition with a shared step ceiling
- **WHEN** each arm tool is invoked
- **THEN** the Lunate adapter command carries `--max-steps` with that ceiling, the mini-swe-agent
  command sets `agent.step_limit` to it, and the FreeHand runtime config sets `max_turns` to it

#### Scenario: An older definition keeps its recorded limits

- **GIVEN** an existing definition whose instance timeout is top level and whose baseline step and
  cost limits sit under `baseline`
- **WHEN** the definition loads and its arms resolve
- **THEN** its recorded timeout, step ceiling and cost cap are unchanged

### Requirement: A prompt class selects the small overlay in the prepared home

A Lunate arm MAY name `promptClass` as `frontier`, `standard` or `small`. The orchestrator SHALL
reject an unknown or non-string class and a class on a non-Lunate arm. For a Lunate arm naming a
class, the orchestrator SHALL prepare a home whose `settings.json` sets
`profiles.<id>.promptClass` to that class and binds `usages.chat` to that profile, with the arm's
model and provider entry, so the product composes its own class overlay rather than a harness
flag or framing. The arm SHALL keep the product's tool set and pass no framing or hint. The row
and arm summary SHALL record the class beside the arm's numbers.

#### Scenario: The overlay arm's prepared home sets profiles.<id>.promptClass

- **GIVEN** a Lunate arm naming `promptClass: "small"`
- **WHEN** the orchestrator prepares its home
- **THEN** the home's `settings.json` carries a profile with `promptClass: "small"` and
  `usages.chat` bound to that profile, and the profile names the arm's model

#### Scenario: The base arm runs with no class home

- **GIVEN** a Lunate arm with no `promptClass`
- **WHEN** the orchestrator prepares its home
- **THEN** it prepares no class home and the arm runs with no prepared home

#### Scenario: An unknown class or a class on a baseline arm is refused

- **GIVEN** a run definition whose arm names `promptClass: "tiny"`, or a non-Lunate arm names a
  class
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted classes, and starts no instance

#### Scenario: The overlay arm measures the product setting, not a harness flag

- **GIVEN** a Lunate `small`-class arm
- **WHEN** the orchestrator builds its adapter command
- **THEN** it passes no framing and no harness prompt hint, and the class reaches the product only
  through the prepared home

#### Scenario: The summary records the class an arm ran with

- **GIVEN** a run whose Lunate arms are base and `small`-class arms
- **WHEN** the orchestrator writes the arm summary and instance row
- **THEN** each names the `promptClass` it ran with, `null` for the base arm and `"small"` for the
  class arm
