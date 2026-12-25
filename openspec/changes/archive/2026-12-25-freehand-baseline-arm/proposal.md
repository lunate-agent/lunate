## Why

The SWE-bench comparison currently has one external baseline arm, mini-swe-agent. A second
baseline, Microsoft FreeHand, gives the comparison a different agent design — a single `bash`
tool, a model-edited transcript and no edit format — on the same instances and models, so a gap
can be read against more than one external harness. FreeHand has no sandbox of its own, so it
must run inside the eval container and its patch must be collected externally as a `git diff`.

## What Changes

- Add a `freehand` tool arm to the SWE-bench harness beside `mini-swe-agent`, with its own
  committed config at `eval/swebench/freehand.json` pinned to FreeHand commit
  `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), using `provider: "openai-chat"` and the
  opencode-go OpenAI-compatible `api_base`.
- Stage FreeHand's session-dir shape (`src/freehand/runtime/`, `prompt.md`, `config.json`,
  `task.md`, `transcript.json`, `log/`, `.state/`) into the task container from that pinned
  commit and run it only through the container's launcher, never on the host.
- Collect the patch externally as a `git diff` of `/testbed` and read the per-instance result
  from `.state/meta.json`; a missing `meta.json` is an infrastructure failure (`no_session`), not
  an arm result.
- Map FreeHand stop reasons onto harness statuses: `done` (a reply without a tool call) is a
  completed run, while `max_turns`, `max_cost_usd`, `context_full` and `error` are failures with
  the reason preserved.
- Price the arm from `meta.json`'s `cost_usd` field, so no API-price table entry is required for
  it; the price pre-flight accepts a `freehand` arm without a registry price.
- Document the arm in `eval/README.md` and cover the config, patch collection, missing-meta
  infrastructure classification, stop-reason mapping and container-only launcher with tests.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: adds FreeHand as a second external baseline tool with a pinned committed
  config, container-only session-dir execution, external `git diff` patch collection, `meta.json`
  result and stop-reason mapping, missing-meta infrastructure classification, and self-reported
  `cost_usd` pricing.

## Impact

- `eval/swebench/freehand.json` — the committed FreeHand config and commit pin.
- `scripts/eval/swebench_freehand.py` — staging, container command, result and stop-reason
  mapping, patch collection and official-evaluation handoff.
- `scripts/eval/swebench_run.py`, `scripts/eval/swebench_run_support.py`,
  `scripts/eval/swebench_pricing.py` — tool selection, definition validation, summary rendering
  and price pre-flight for the new arm.
- `tests/scripts/test_swebench_freehand.py` — the acceptance tests.
- `eval/README.md`.
- No product (C#) code, public API, NuGet package or session-format change. Docker, the official
  images and live credentials stay on the run host; tests use fake runners and local fixtures.
