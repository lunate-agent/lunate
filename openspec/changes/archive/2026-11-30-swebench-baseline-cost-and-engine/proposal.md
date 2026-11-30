## Why

`#1068` fixed the baseline arm's counting and its green exit, but the arm still ran one instance of
fifty. The rerun on the box (`main` @ `52ebe30`) aborted every instance at its first model call with
`Cost must be > 0.0, got 0.0, perhaps it's not registered?` — so the arm stopped at
`astropy__astropy-12907`, the run exited 1 honestly, and the baseline's numbers stayed unavailable.
The wiring looked right: `eval/swebench/litellm-models.json` prices `openai/deepseek-v4.1-flash` and
`baseline_command()` passes it as `model.litellm_model_registry`.

The registry is not the problem. mini-swe-agent 2.4.6 does apply `model.litellm_model_registry`
(`LitellmModel.__init__` → `litellm.utils.register_model`), and litellm prices a registered model
correctly — verified against mini-swe-agent 2.4.6 with the pinned registry. What changed is litellm:
a current litellm bills a **provider-stated** `usage.cost` before it ever consults the price map.
The baseline calls the model as `openai/deepseek-v4.1-flash` against the OpenCode Go endpoint, and
OpenCode Go's `usage.cost` is what hit the prepaid balance — **0 inside the plan**. litellm therefore
returns `0.0` for every call, mini-swe-agent's `cost > 0` guard raises, and the instance aborts. The
same litellm ships a first-class `opencode_go` provider that is billed from the price map (never from
`usage.cost`), so the arm's own model alias is what decides whether the registry is consulted at all.

A second layer was also missing on the box: mini-swe-agent drives the container itself, by shelling
out to the `docker` CLI (`DockerEnvironmentConfig.executable`, default `docker`), while the runner
passes its engine as `--docker podman` only to the orchestrator's own pull/rmi calls. Nothing put a
`docker` command in place, so the arm failed with `FileNotFoundError: 'docker'` before its first model
call. The run's instructions do not mention it.

## What Changes

- The pinned baseline runs its model under the **`opencode_go` provider alias** in
  `eval/swebench/run.json` (`opencode_go/deepseek-v4.1-flash`) instead of `openai/…`, so litellm
  prices the call from the price map instead of billing the plan's zero `usage.cost`.
  `eval/swebench/litellm-models.json` prices that alias under its own provider key, at the same
  per-token rate the Lunate arms' catalog (`src/Lunate.Ai/models.json`, `opencode-go/…`) charges, so
  the three arms stay comparable. The registry's `deepseek-v4.1-flash` and `openai/…` keys stay
  identical to it.
- The baseline arm forwards `OPENCODE_GO_API_KEY` into mini-swe-agent's environment under its own
  name, because that is the variable the `opencode_go` provider reads; `OPENAI_API_KEY` stays for the
  OpenAI-shaped route.
- `baseline_environment()` passes the run's container engine (`--docker`, default `docker`) to
  mini-swe-agent as `MSWEA_DOCKER_EXECUTABLE`, so a podman host runs the arm without a shim.
- `eval/README.md` states the `docker` shim requirement for the baseline arm: mini-swe-agent shells
  out to `docker` itself, so an engine passed as `--docker podman` reaches the arm only through
  `MSWEA_DOCKER_EXECUTABLE` (mini-swe-agent ≥ 2.4.6) or a `docker`→`podman` shim on `PATH`, and the
  arm's own run instructions say so.
- Tests pin the alias/provider/registry agreement (the command runs an alias the registry prices, at
  the Lunate arms' rate), the forwarded credential and engine, and keep the aggregation and
  short-arm-failure tests that bind the two halves together.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the pinned baseline arm is priced under the provider litellm bills its model
  from, at the Lunate arms' own token rate, so a per-instance cost is positive and the arm runs the
  whole sample; the baseline arm runs on the run's container engine and the run's instructions state
  the `docker` command it needs.

## Impact

- `eval/swebench/run.json` — the baseline arm's model alias and the credential it forwards.
- `eval/swebench/litellm-models.json` — the baseline model's price under its own provider key.
- `eval/swebench/mini-swe-agent.yaml` — the session header comment (LiteLLM's `opencode_go` provider
  sends its own; the arm still pins the session id).
- `scripts/eval/swebench_baseline.py` — the provider/price rationale in `baseline_command()`, the
  credential and container engine in `baseline_environment()`.
- `tests/scripts/test_swebench_run.py` — the alias/price, credential and engine tests.
- `eval/README.md`.
- No product (C#) code, no public API, no new NuGet package, no session-format change. Docker, the
  official images and live credentials stay on the run host; the harness is exercised with fake
  runners, and the cost path is checked against mini-swe-agent 2.4.6 on a fake endpoint.
