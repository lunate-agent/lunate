## Context

The SWE-bench orchestrator runs Lunate arms through the adapter and one external baseline,
mini-swe-agent, through `scripts/eval/swebench_baseline.py`. FreeHand is a second external
baseline with a different shape: it has no edit tool, no sandbox and no patch output. Its
session-dir invocation is stdlib-only Python and is recommended for evals, while its CLI needs
Python 3.10+ and extras. The eval container is the only boundary FreeHand runs inside.

## Goals / Non-Goals

- Goals: add a `freehand` tool arm beside `mini-swe-agent`; pin its source to commit
  `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`; stage its session dir into the task container; run
  it only through the container; collect the patch as a `git diff`; read `.state/meta.json` for
  status, turns and `cost_usd`; map stop reasons onto harness statuses; classify a missing
  `meta.json` as `no_session` infrastructure.
- Non-Goals: no product (C#) changes, no new NuGet packages, no API-price table entry for
  FreeHand, no change to the pinned `eval/swebench/run.json` three-arm definition, and no live
  model or container run in tests.

## Decisions

- **Tool name and selection.** Add `freehand` to `ARM_TOOLS`. A definition names an arm with
  `"tool": "freehand"`; the runner selects the runner per model's tool. `--arm baseline` runs all
  non-Lunate arms (mini-swe-agent and FreeHand) in one baseline pass, and `--arm freehand` runs
  only FreeHand. This keeps existing `--arm baseline` behaviour for definitions with only
  mini-swe-agent while letting a definition carry both baselines.
- **Committed config.** `eval/swebench/freehand.json` is FreeHand's config template plus the
  commit pin. It names `provider: "openai-chat"`, the opencode-go OpenAI-compatible `api_base`,
  `api_key_env: "OPENCODE_GO_API_KEY"`, `auth: "api_key"`, `stream: false`,
  `prompt_cache_key: false`, `workdir: "/testbed"` and the baseline step limit. At run time the
  model id, remaining cost cap and definition `apiBase` overlay it.
- **Staging.** The harness downloads the pinned commit tarball once per run into the run tree
  (or uses an injected local source for tests), extracts only `src/freehand/runtime/` and
  `prompt.md`, and copies them into the per-instance session dir with `config.json`, `task.md`,
  `transcript.json`, `log/` and `.state/`. The session dir is mounted into the container; the
  host never executes FreeHand.
- **Container-only launcher.** The launcher is `docker run --entrypoint /bin/bash <image> -lc
  "bash /freehand-run/run.sh"` with the session dir mounted at `/freehand-session`. The container
  script exports `FREEHAND_SESSION=/freehand-session`, runs `bash /freehand-session/src/run.sh`,
  then runs the existing Python 3.6-compatible patch collector to write `patch.diff` from
  `git diff HEAD --binary`.
- **Result and status mapping.** Read `.state/meta.json`. `done` is completed; `max_turns`,
  `max_cost_usd`, `context_full` and `error` are failures with `freehand <status>` preserved. A
  missing or unreadable `meta.json` uses the one `no_session_failure` classifier so the summary
  counts it as infrastructure. Spend is the positive `cost_usd`; missing or non-positive is
  unpriced, matching the baseline rule. The price pre-flight records FreeHand as priced by
  `meta.json` and does not require a registry entry.
- **Official evaluation.** FreeHand writes a prediction from `patch.diff` and invokes the same
  official `swebench.harness.run_evaluation` handoff as mini-swe-agent, so its resolved count is
  official.

## Risks / Trade-offs

- [FreeHand source download needs host network] -> The pinned commit is cached per run tree and
  tests inject a local source; a staging failure is recorded as a row failure rather than
  executing anything on the host.
- [Official images may ship Python older than 3.9] -> The card pins the session-dir shape as
  stdlib-only Python 3.9+; the harness does not install extras or fall back to the CLI.
- [A missing meta.json could hide a started run] -> The card requires it be an infrastructure
  failure; using `no_session` keeps it out of resolved/unresolved and makes the run incomplete.

## Migration Plan

Additive harness support only. Existing definitions without a `freehand` arm behave unchanged;
definitions can add a `freehand` arm entry with the same model id and credential as a Lunate arm.

## Open Questions

None. The card's choices are carried out; the pinned `run.json` definition stays at its three
Lunate arms because the existing spec pins that definition and the card asks for the arm and its
config in the harness.
