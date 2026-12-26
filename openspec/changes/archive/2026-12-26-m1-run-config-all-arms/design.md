## Context

The SWE-bench harness already supports three arm tools (`lunate`, `mini-swe-agent`, `freehand`),
a per-arm `printOverlay` home, a global `limits.maxCostUsd`/`maxTimeSeconds`, a top-level
`instanceTimeoutSeconds`, and `baseline.stepLimit`/`costLimitUsd`. M1 needs one definition naming
eight arms across two models with identical comparison limits, and an arm that selects the shipped
`small` prompt class through the product's own profile setting.

## Goals / Non-Goals

- Goals: commit `eval/swebench/m1.json` with the eight arms over `instances.txt`; express the
  `small`-class overlay as a prepared home with `profiles.<id>.promptClass: small`; resolve one
  shared step ceiling, per-instance cost cap and instance timeout for every arm; make FreeHand's
  effective `max_turns` that ceiling regardless of the pin; keep the FreeHand commit/version
  single-sourced from `eval/swebench/freehand.json`.
- Non-Goals: no product changes, no new packages, no live eval/container run, no change to the
  existing `run.json`, `frontier.json`, `print-overlay.json` or `local.json` definitions, and no
  change to the run's one-cap spending model.

## Decisions

- **New committed definition, not rewriting `run.json`.** `eval/swebench/m1.json` follows the
  repository's per-comparison definition pattern (`run.json`, `frontier.json`,
  `print-overlay.json`, `local.json`). Its arms are named by role and model class:
  `lunate-base-gpt-6-luna`, `lunate-base-budget`, `lunate-small-class-gpt-6-luna`,
  `lunate-small-class-budget`, `mini-swe-agent-gpt-6-luna`, `mini-swe-agent-budget`,
  `freehand-gpt-6-luna` and `freehand-budget`, all over `instancesFile: "instances.txt"`.
- **Shared limits live in `limits`.** The new definition puts `maxSteps: 50`, `maxCostUsd: 7.5`,
  `maxTimeSeconds: 1800` and `instanceTimeoutSeconds: 1800` in `limits`. The loader accepts the
  existing top-level `instanceTimeoutSeconds` and `baseline.stepLimit`/`costLimitUsd` for older
  definitions, but a definition's `limits.maxSteps` wins for all arms. A shared helper resolves
  an arm's effective limits; `adapter_command` forwards `--max-steps`/`--max-time`/`--timeout`
  to Lunate, and baseline/FreeHand use the same cost cap, step ceiling and timeout. The existing
  run cap spending model still splits the remaining run budget among arms in flight.
- **`promptClass` is a Lunate arm field with a prepared home.** Validation accepts a known class
  (`frontier`, `standard`, `small`) only on a Lunate arm. Its home mirrors the doc-search class
  arm: a provider entry from the repository preset with an `env:` credential reference, a
  `bench-chat` profile naming the arm's model and `promptClass`, and `usages.chat` bound to it.
  The profile is what the product composes, so the overlay is measured as the product setting and
  not a harness flag. The arm passes no framing and keeps the product's tool set; the overlay and
  base arms differ only in the class field.
- **FreeHand step ceiling wins over the pin.** `freehand_config_for` always writes the resolved
  shared `maxSteps` to `max_turns` after loading `freehand.json`, so a pin/upstream value of 1000
  cannot leak into the comparison. The arm does not repeat the commit or version: the harness
  still reads them from the one committed pin, and the definition only uses `tool: "freehand"`.
- **Same models for baselines as their Lunate counterparts.** `mini-swe-agent` and FreeHand arms
  name both `opencode-go/gpt-6-luna` and `opencode-go/deepseek-v4.1-flash`; the committed baseline
  block carries both aliases, endpoints and credentials, and the gpt baseline arm pins its rate
  because the committed registry omits the `opencode_go/gpt-6-luna` entry. The price pre-flight
  therefore resolves all eight arms without a registry change for FreeHand.
- **Prompt class recorded.** Rows and arm summaries carry `promptClass`, like `framing` and
  `printOverlay`, so the M1 comparison report distinguishes base from class arms.

## Risks / Trade-offs

- [A new config path unknown to operators] -> Document `eval/swebench/m1.json` in the committed
  definition table and run example in `eval/README.md`.
- [A pin already carries `max_turns: 50`] -> The test overrides the pin with `max_turns: 1000` and
  proves the resolved FreeHand config still uses the shared ceiling.
- [A shared `limits` key vs existing top-level timeout] -> Keep both shapes valid; new configs use
  `limits.instanceTimeoutSeconds`, old configs keep loading unchanged.

## Migration Plan

Additive: existing definitions load unchanged through their existing keys. New definitions may
put shared limits in `limits` and set `promptClass` on a Lunate arm; no existing config is edited.

## Intent decisions (grill-me)

- **Which config file?** New `eval/swebench/m1.json`; existing definitions serve other comparisons
  and their pinned specs/tests. The card asks for one run config, not a rewrite of `run.json`.
- **Arm names and tiers?** Name each arm by role and model class, with `tier` `frontier` for the
  `gpt-6-luna` arms and `budget` for the deepseek arms, so pairs are unambiguous in reports.
- **Where do shared limits live?** In the new config's `limits` (`maxSteps`, `maxCostUsd`,
  `maxTimeSeconds`, `instanceTimeoutSeconds`); older definitions' top-level timeout and baseline
  step/cost keys remain fallbacks.
- **How is the small class selected?** A `promptClass: "small"` arm field builds a prepared home
  with `profiles.bench-chat.promptClass: "small"` and `usages.chat` bound to it; no `--framing`
  and no harness hint.
- **Does FreeHand's pin still own the version?** Yes. The config names `tool: "freehand"` only;
  commit `e4bfb390`/v0.1.6 stays in `eval/swebench/freehand.json`, and the effective runtime
  config overrides `max_turns` from the shared 50-step ceiling.
- **What cap and timeout values?** $7.50 and 1800s (matching the committed frontier/print-overlay
  definitions that also measure `gpt-6-luna`), with the 50-step ceiling the product and baselines
  already use.

## Open Questions

None. The card's choices are carried out without a maintainer architecture decision.
