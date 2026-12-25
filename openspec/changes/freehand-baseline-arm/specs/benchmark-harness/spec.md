## ADDED Requirements

### Requirement: FreeHand is a second baseline arm

The SWE-bench harness SHALL run Microsoft FreeHand as a second external baseline tool beside
`mini-swe-agent`, on the same instances and models, through the opencode-go provider's
OpenAI-compatible surface, and only inside the eval container. The arm's committed config at
`eval/swebench/freehand.json` SHALL parse, pin FreeHand commit
`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), name `provider: "openai-chat"` and use the
same `api_base` mechanism the opencode-go provider uses. The harness SHALL stage FreeHand's
session-dir shape into the task container from that pinned commit and run it through the
container's launcher, never on the host. The patch SHALL be collected externally as a `git diff`
of the workdir, because FreeHand reports no patch of its own, and the per-instance result SHALL be
read from `.state/meta.json`. A run whose `meta.json` is missing SHALL be classified as an
infrastructure failure (`no_session`) rather than a failed instance. The arm's stop reasons SHALL
map onto harness statuses: a reply without a tool call (`done`) is a completed run, while
`max_turns`, `max_cost_usd`, `context_full` and `error` are failures with their reason preserved.
The arm SHALL price from `meta.json`'s `cost_usd` field, so no API-price table entry is required
for it.

#### Scenario: The FreeHand config pins the commit and endpoint

- **GIVEN** the committed `eval/swebench/freehand.json`
- **WHEN** the harness parses it
- **THEN** it pins commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, names
  `provider: "openai-chat"`, and its `api_base` is the opencode-go OpenAI-compatible endpoint the
  run definition uses

#### Scenario: The patch is a git diff of the workdir

- **GIVEN** a FreeHand instance whose `meta.json` carries no patch and whose workdir has a
  tracked edit
- **WHEN** the harness collects the instance's patch
- **THEN** the patch is the `git diff` of the workdir, the prediction carries that diff, and the
  arm does not rely on a patch reported by FreeHand

#### Scenario: A missing meta.json is an infrastructure failure

- **GIVEN** a FreeHand run whose `.state/meta.json` is missing
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `no_session` infrastructure failure, the arm counts it apart from
  resolved and unresolved, and it is not reported as an ordinary failed instance

#### Scenario: Stop reasons map onto harness statuses

- **GIVEN** FreeHand `meta.json` results with status `done`, `max_turns`, `max_cost_usd`,
  `context_full` and `error`
- **WHEN** the harness maps each result onto its row status
- **THEN** `done` is a completed run and each other status is a failure whose reason preserves
  that status

#### Scenario: FreeHand runs only inside the eval container

- **GIVEN** a FreeHand arm starting an instance
- **WHEN** the harness launches it
- **THEN** the launcher is the container engine's `run` command with the session dir mounted into
  the task image, and FreeHand is never executed on the host

#### Scenario: The arm prices from meta.json cost_usd

- **GIVEN** a FreeHand `meta.json` carrying a positive `cost_usd`
- **WHEN** the harness records the instance's spend and runs the price pre-flight
- **THEN** the row's spend is that `cost_usd` and the pre-flight accepts the arm without an
  API-price table entry for it
