## Context

The pinned three-arm run (`eval/swebench/run.json`) has one mini-swe-agent arm beside the two Lunate
arms. `scripts/eval/swebench_baseline.py` runs one instance per `mini-extra swebench-single`
invocation, hands the patch to the official evaluation, and reads the instance's own spend from the
trajectory (`info.model_stats.instance_cost`), which mini-swe-agent computes through LiteLLM.
`scripts/eval/swebench_run.py` stops an arm when a row's spend is unpriced, so a zero-cost instance
does not merely fail one instance: it ends the arm.

On the box the arm ran one instance of fifty. The trajectory log ended in
`Cost must be > 0.0, got 0.0, perhaps it's not registered?` for `openai/deepseek-v4.1-flash`, the
model registered in `eval/swebench/litellm-models.json` and named through
`-c model.litellm_model_registry=<abs path>`.

```
mini-extra swebench-single --model openai/deepseek-v4.1-flash
  -c model.litellm_model_registry=eval/swebench/litellm-models.json
  └── LiteLLM completion -> https://opencode.ai/inference/go/openai/v1
        └── provider "openai"                      registry prices openai/deepseek-v4.1-flash
        └── response.usage.cost == 0.0             (OpenCode Go's prepaid charge, 0 inside the plan)
        └── completion_cost() bills usage.cost      -> 0.0    registry never consulted
  └── LitellmModel._calculate_cost: cost <= 0 -> RuntimeError -> instance aborts
swebench_run: row spendUsd == None -> unknown_spend -> arm stops after one instance
```

The wiring is not the bug: mini-swe-agent 2.4.6 applies `model.litellm_model_registry` in
`LitellmModel.__init__` (`litellm.utils.register_model`), and a current LiteLLM prices the registered
model correctly when no provider-stated cost is present. Two things combine instead:

1. LiteLLM bills a provider-reported `usage.cost` before it looks at the price map
   (`litellm_core_utils.core_helpers.billed_usage_cost`). OpenCode Go reports `usage.cost` as what hit
   the prepaid balance — 0 inside the plan — and the model's list price under
   `usage.opencode.list_cost`.
2. LiteLLM names the arm's provider from the model string. `openai/…` is the `openai` provider, so
   the zero `usage.cost` is billed. `opencode_go/…` is first-class in the same LiteLLM: it is listed
   in `PROVIDERS_BILLED_FROM_THEIR_OWN_USAGE_FIELDS`, so `billed_usage_cost` returns nothing and
   `completion_cost` falls through to the price map, where the registry prices the model.

A second, earlier failure on the same box (`FileNotFoundError: 'docker'`) has the same shape:
mini-swe-agent's `DockerEnvironmentConfig.executable` defaults to `docker` (or
`$MSWEA_DOCKER_EXECUTABLE`), while the runner passes its engine as `--docker podman` only to the
orchestrator's own `docker pull`/`rmi` calls. Nothing put a `docker` command in the arm's `PATH`.

## Goals / Non-Goals

**Goals:**

- The pinned baseline arm prices every instance positively, so it runs the whole sample and its
  official reports aggregate to `sampleSize`.
- The baseline is priced at the same per-token rate the Lunate arms' catalog charges, so spend and
  cost per resolved instance stay comparable across the three arms.
- The baseline arm uses the run's own container engine, and the run's instructions state the `docker`
  command it needs.
- The price choice is visible where it is made: in the code that builds the arm's command and
  environment, and in the run definition and registry data.

**Non-Goals:**

- Re-running the 50-instance arm on the box. Docker, the official images and live credentials live
  there; the card lists the rerun as a maintainer step after the merge.
- Changing the cost cap, the short-arm rule, the official-evaluation handoff or the summary schema.
- Changing the Lunate arms, the product (C#) code, or the session format.

## Decisions

### The baseline names the `opencode_go` provider, not `openai`

`eval/swebench/run.json` maps the arm's model id to `opencode_go/deepseek-v4.1-flash`. That is the
provider LiteLLM bills from the price map for this endpoint; `openai/…` makes it bill the plan's zero
`usage.cost` first, which is the abort the card reports. The alias is data, so the change stays in the
run definition that already carries the alias, and `baseline_command()` keeps passing
`model.litellm_model_registry` unchanged. Verified against mini-swe-agent 2.4.6 + LiteLLM 1.111.1 on a
fake OpenAI-shaped endpoint: `openai/…` + `usage.cost = 0` yields `0.0` (the abort); `opencode_go/…`
yields the registry price, with `usage.cost` present or absent.

*Alternatives considered:* `cost_tracking: ignore_errors` for mini-swe-agent. Rejected: it makes
`instance_cost` zero, and the cost-cap requirement treats a non-positive baseline `instance_cost` as
unpriced, so the arm would stop after the first instance with the same shortfall — the card's second
half would be "fixed" into the same failure. Pricing the trajectory ourselves from its token lanes was
the other candidate; it would need a mini-swe-agent trajectory parser and would lose the agent's own
cost limit, and it is unnecessary once the provider bills from the price map.

### The registry prices the alias under its own provider key, at the Lunate arms' rate

`eval/swebench/litellm-models.json` gains `opencode_go/deepseek-v4.1-flash` with `litellm_provider:
opencode_go` and the same input/output/cache-read rates the Lunate catalog
(`src/Lunate.Ai/models.json`) charges for `opencode-go/deepseek-v4.1-flash` (0.15 / 0.6 / 0.003 per
million tokens). LiteLLM's own catalog prices that provider row at twice the rate, so leaving the
registry out would make the baseline's spend and cost per resolve incomparable with the Lunate arms;
a test asserts the registry's rates equal the catalog's. The existing `openai/…` and bare
`deepseek-v4.1-flash` keys stay, at the same rates, so a committed older definition still resolves the
same price.

### The arm's environment carries the provider credential and the run's engine

`baseline_environment()` now forwards `OPENCODE_GO_API_KEY` under its own name (the variable
LiteLLM's `opencode_go` provider reads) beside the OpenAI-shaped pair it already set, and passes the
run's engine, `definition["_docker"]` (the `--docker` value, default `docker`), as
`MSWEA_DOCKER_EXECUTABLE`. mini-swe-agent reads that variable when its Docker environment config is
built, so a podman host runs the arm without a shim; a mini-swe-agent older than the variable still
needs a `docker`→`podman` shim, which is why the instructions name both.

### The instructions state the `docker` requirement

`eval/README.md`'s SWE-bench sections gain the requirement next to the arm command: mini-swe-agent
drives the container through the `docker` CLI itself, so the runner's `--docker podman` reaches the
arm only through `MSWEA_DOCKER_EXECUTABLE` (which the orchestrator sets) or a `docker`→`podman` shim
on `PATH`, with the shim command shown. The same section records why the baseline alias names
`opencode_go` and what the registry prices.

## Risks / Trade-offs

- [The provider's own list price (`usage.opencode.list_cost`) is not what the registry says.] -> The
  arm bills from the price map because `opencode_go` is in LiteLLM's
  `PROVIDERS_BILLED_FROM_THEIR_OWN_USAGE_FIELDS`, so the registry's rate wins; the rates are the ones
  the Lunate arms are charged, which is what a comparison needs. The provider's figure stays in the
  trajectory for a reader.
- [An older LiteLLM has no `opencode_go` provider.] -> Then the alias fails loudly at the first call
  and the run reports a short arm with exit 1, instead of silently billing zero; the run definition
  already pins mini-swe-agent's version and documents the alias.
- [A mini-swe-agent older than `MSWEA_DOCKER_EXECUTABLE` needs a shim.] -> Stated in the run's
  instructions, with the shim command; the pinned version honours the variable.
- [The engine name may be a path.] -> `MSWEA_DOCKER_EXECUTABLE` is a path-or-name setting in
  mini-swe-agent, and `--docker` already accepts a path, so both pass through unchanged.

## Migration Plan

Data-only changes to the committed run definition and price registry; no migration. The committed
five-instance summary and the archived definitions remain records and are not re-rendered. The next
run on the box produces the baseline's numbers with this wiring.

## Open Questions

None. No in-force ADR constrains how `scripts/eval/` prices a benchmark arm or which container CLI an
external harness uses; the change is contained in `scripts/eval/`, `eval/` and its tests.
