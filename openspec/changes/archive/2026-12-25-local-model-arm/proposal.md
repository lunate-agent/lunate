## Why

Every SWE-bench comparison today spends provider money, which caps how often a measurement can be re-run and makes a wide model sweep impractical. The harness already speaks the OpenAI chat shape to a run definition's endpoint, so open models served on a local box can be measured with no API cost by adding a committed local run config rather than new model plumbing.

## What Changes

- Commit a local run definition at `eval/swebench/local.json` for the OpenAI-compatible endpoint on Wall-E serving Lemonade's `qwen4`: the base URL, model id, `openai-chat` API family, and a declared context window, with no credential field on the arm.
- Record the local model id in `eval/swebench/litellm-models.json` at zero cost so the report prices its token lanes and steps at zero instead of leaving the rows unpriced.
- Have the harness build the local arm's prepared home as a user catalog entry (`models.json`) carrying the endpoint, API family, context window and zero pricing, so the product reaches the foreign endpoint with its existing no-real-key path and resolves sizes and compaction from the declared window.
- Probe each local endpoint before the first instance starts and fail as an infrastructure failure naming the unreachable endpoint, writing no instance row.
- Document the local arm, its config and the endpoint preflight in `eval/README.md`, and update the `benchmark-harness` spec.

## Capabilities

### New Capabilities

### Modified Capabilities

- `benchmark-harness`: a run definition may name a local OpenAI-compatible arm (endpoint, API family, context window, no credential), its model is priced from the committed registry at zero, its prepared home binds the local catalog entry, and an unreachable endpoint stops the run as an infrastructure failure before any instance starts.

## Impact

- `eval/swebench/local.json` — the committed local run config.
- `eval/swebench/litellm-models.json` — the local model's zero-price registry entry.
- `scripts/eval/swebench_run_support.py`, `scripts/eval/swebench_pricing.py`, `scripts/eval/swebench_run.py`, `scripts/eval/swebench_support.py`, `scripts/eval/swebench.py` — local arm validation, prepared home, zero-price resolution and endpoint preflight.
- `tests/scripts/` — acceptance tests for the config, zero-priced report and unreachable endpoint.
- `eval/README.md`.
- No product (C#) code, public API, NuGet package or session-format change; the product already supports a foreign endpoint with no real key and a user catalog model entry.
