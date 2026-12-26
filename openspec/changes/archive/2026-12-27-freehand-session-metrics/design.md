## Context

FreeHand v0.1.6 runs a headless task loop and writes its own session directory: `.state/meta.json`
carries the loop counters (`turn`, `model_calls`, cumulative `input_tokens`, `output_tokens`,
`cost_usd`, `cost_known`, `status`, `finish_summary`) and `log/stderr.log` carries the harness
status lines and the final `finished: <status> after <N> turns, $<cost>` line. It writes no Lunate
trajectory, so the harness currently reports `steps: 0`, `inputTokens: null` and `outputTokens:
null`, and the summary's `no_session_failure` reads zero steps as an instance that never started.

```mermaid
sequenceDiagram
    participant Runner as swebench_freehand
    participant Container as FreeHand container
    participant Session as session dir
    Runner->>Container: docker run with session dir mounted
    Container->>Session: write .state/meta.json and log/stderr.log
    Runner->>Session: read meta.json and stderr.log after exit
    Runner->>Runner: turns -> steps, token totals -> input/output, cost -> spendUsd
    Runner->>Runner: shared no_session_failure + signal_failure classify the row
```

## Goals / Non-Goals

**Goals:**
- Give a FreeHand row real `steps`, `inputTokens`, `outputTokens` and `spendUsd` from its own
  session meta and log, so the row is an arm result and reaches the arm's steps-per-resolved figure.
- Keep fields the arm cannot report null, keep `no_session` for a genuinely empty session, and keep
  the signal-kill and provider-rejection classifications ahead of the zero-step rule.

**Non-Goals:**
- No new dependency, product change, FreeHand pin change or synthetic trajectory for FreeHand.
- No phase split or edit-step counts for an arm that has no Lunate event stream.
- No change to existing Lunate, adapter or mini-swe-agent metrics.

## Decisions

- **Read FreeHand's own keys first.** FreeHand's real `meta.json` uses `turn`,
  `input_tokens`, `output_tokens` and `cost_usd`; the existing FreeHand reader looked for `turns`
  and a nested `tokens` object, so it reported zero and null. Read the real keys, while keeping the
  older `turns`/`tokens` aliases accepted by the existing tests. Fall back to the last
  `log/stderr.log` status line (`total in ... out ...`) and final `finished ... after N turns` line
  for fields meta cannot provide.
- **Spend prefers meta's positive `cost_usd`.** Meta keeps six decimals while FreeHand's log prints
  two, so meta is the precise cost; a positive cost parsed from the log is a fallback when meta has
  none. A missing or non-positive cost stays `None` (unpriced), as the arm's pricing requirement
  already states.
- **One no-session classifier.** A missing meta keeps the existing `no_session` outcome; a session
  that reports zero turns with no stronger classification is passed through `no_session_failure`
  with zero steps, so a genuinely empty FreeHand session remains infrastructure. A signal exit with
  no `exit-code` file and no patch still wins as `killed`, and a provider `MissingSessionID`
  rejection keeps `rejected`. A field the session does not report stays null, so absence is not
  turned into a synthetic zero that would trigger the zero-step rule.
- **No synthetic trajectory.** The row is filled in `run_freehand_instance` from the session files
  the container already wrote; no fake `usage_updated` stream is manufactured.

## Risks / Trade-offs

- [FreeHand changes its meta key or log wording after a pin bump] -> read meta and log separately
  and fall back across them; a missing field stays null rather than zero, and tests pin the v0.1.6
  shapes.
- [Log cost is rounded to two decimals] -> use meta's `cost_usd` when positive and the log only as
  fallback, so a real arm's spend stays precise.
- [A zero-turn session with a completed-looking status] -> classify through the shared
  `no_session_failure` so the zero-step rule is not weakened; the card requires this for FreeHand.

## Migration Plan

Additive harness-only change. Recorded FreeHand runs can be re-read next time the harness runs;
existing arm files are not rewritten by this change. Rollback is reverting the harness change; no
stored data or product state is migrated.

## Open Questions

None. This is a harness-only fix in `scripts/eval/`; no in-force ADR constrains reading an external
arm's own session files.
