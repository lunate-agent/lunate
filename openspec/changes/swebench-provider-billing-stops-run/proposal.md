## Why

A provider billing or auth wall does not stop a published SWE-bench run today: it kills instances
one by one and leaves a summary that reads as an ordinary finished run, so the failure is invisible
except in the per-row text. Run `1044-frontier-baseline` (2026-12-09) spent its cap with 14 instances
that had 0 steps and `exit 1`, every one an `HTTP 402` from OpenRouter, and still wrote
`capReached: false`, `shortArms: []`, `failed: false`; the provider had `$2.46` left of a `$60`
balance when the run started and nothing compared that with the run's cap before spending.

## What Changes

- **Pre-flight, before any spend.** The orchestrator asks each arm's provider for its remaining
  balance/quota before the first instance and refuses to start when it is below the run's cap,
  naming the remaining amount, the cap and the provider's reset time when it states one. It reads
  OpenRouter's `GET /api/v1/credits` and opencode-go's `GET https://opencode.ai/inference/go/v1/usage`
  (rolling/weekly/monthly percent with `resetsAt`), both named as data in the run definition so a
  test points them at a local stub and no test reaches a live API.
- **During the run.** An instance whose evidence records an `HTTP 401` or `HTTP 402` (or the
  provider's own quota message) stops the arm at once: the in-flight instance finishes and is
  recorded, no new instance starts, and the row's failure is the infrastructure error instead of
  `exit 1`/`empty patch`.
- **The summary carries the infrastructure failure.** `summary.json` gains a top-level
  `infraFailure: {kind, status, message, remaining}` (billing for 402/quota, auth for 401) beside the
  short-arm failure, and `summary.md` prints it, so "the arm failed for an infrastructure reason"
  never reads as "the model resolved nothing".
- The adapter records the same classification on the instance it ran (`run.json`), prints it, and
  stops its own multi-instance selection after one, matching the orchestrator.
- `eval/README.md` documents the balance pre-flight and the infrastructure stop.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: a published run checks the provider's remaining balance/quota against the
  run's cap before it spends and refuses to start below it; a provider billing/auth wall during the
  run stops the arm, is recorded as infrastructure at the instance, arm and summary level, and is
  printed by the report, rather than being counted as instances that failed to produce a patch.

## Impact

- `scripts/eval/swebench_budget.py` (new) — the provider balance request, its parsing and the
  below-cap refusal.
- `scripts/eval/swebench_infra.py` (new) — the infrastructure classification of an instance's own
  trajectory and log.
- `scripts/eval/swebench_run.py` — the pre-flight call, the loop stop, the row/arm/summary
  `infraFailure` record and its rendered line.
- `scripts/eval/swebench_run_support.py` — definition validation for the `providerBalance` table and
  the rendered summary.
- `scripts/eval/swebench_execution.py`, `scripts/eval/swebench.py` — the adapter's instance record
  and its multi-instance stop.
- `eval/swebench/run.json` — the two balance endpoints as data.
- `tests/scripts/` — the balance refusal, the 402 stop (orchestrator and adapter) and the rendering.
- No product (C#) code, no public API, no new NuGet package, no session-format change. Docker and
  live credentials stay on the run host; the change is exercised with fake runners and a local HTTP
  stub.
