## Why

A FreeHand arm writes its own session directory rather than a Lunate trajectory, so the harness
reports every Lunate-shaped counter as empty: a FreeHand row that resolved its task reads zero
steps and null tokens. The summary fallback then reads zero steps as a session that never started
and records the arm under `no_session` infrastructure failures, so the run fails and the arm
cannot be compared by steps per resolved instance.

## What Changes

- Read a FreeHand arm's own session evidence — `.state/meta.json` and `log/stderr.log` — into the
  existing row fields: FreeHand turns become `steps`, cumulative input/output token totals become
  `inputTokens`/`outputTokens`, and positive spend comes from `meta.json`'s `cost_usd` with the
  arm's log as fallback.
- Leave fields FreeHand cannot report as null rather than zero, and leave `decisionSteps`,
  `semanticSearchCalls`, phases and edit counts as their existing zero or null values.
- Keep `no_session` for a FreeHand run that genuinely produced no turns or no meta, and keep the
  signal-kill rule (`killed` for a signal exit with no `exit-code` file and no patch) and provider
  rejection classification ahead of the zero-step no-session rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the FreeHand baseline arm records its own turns, token lanes and spend from
  its session meta and log, so a resolved FreeHand row is an arm result with real steps and tokens
  in the steps-per-resolved figure rather than a zero-step `no_session` infrastructure failure.

## Impact

- `scripts/eval/swebench_freehand.py` — read FreeHand session meta and stderr log for turns, tokens
  and spend, and classify a genuinely empty FreeHand session as `no_session`.
- `tests/scripts/test_swebench_freehand.py` and fixtures under
  `tests/fixtures/swebench/freehand/` — replay two recorded FreeHand rows and cover empty-session,
  steps-per-resolved and signal-kill cases.
- `eval/README.md` — document the FreeHand session metrics.
- No product (C#) code, public API, NuGet package or session-format change.
