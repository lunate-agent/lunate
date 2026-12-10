## Context

The run host executes `scripts/eval/swebench_run.py` once per run. It loads
`eval/swebench/run.json`, selects the pinned sample, and for each instance starts the adapter
(`scripts/eval/swebench.py`) which starts one official image, runs `lunate -p --json` in it, and hands
the patch to the official evaluation. The orchestrator reads each instance's `run.json` and
trajectory back into one summary row, aggregates rows into arms, and writes `summary.json` /
`summary.md`. The single cost cap already stops the run when the spend reaches it; nothing looks at
the provider side, so a provider that refuses to serve (401/402) is only visible in each row's text.

```
+----------------------------- run host -----------------------------+
|  swebench_run.py                                                   |
|    preflight: collector (existing) -> balance (new)                |
|    run_arm: for instance in subset: start adapter; read row        |
|    merge: summary.json / summary.md                                |
|        |                                  ^                        |
|        v                                  |                        |
|  swebench.py (adapter, one instance)      |  run.json + trajectory |
|    run_instance -> official image         |  + log (files)         |
|        |                                  |                        |
+--------|----------------------------------|------------------------+
         v                                  |
   provider API (chat / credits / usage) <--+
```

The new pieces are a host-side balance request before the loop and a classification of the evidence
the adapter already keeps, both inside `scripts/eval/`. No product boundary changes.

## Goals / Non-Goals

**Goals:**

- Refuse to start a run whose provider cannot cover the run's cap, naming both numbers.
- Stop an arm at the first provider billing/auth wall, leaving the in-flight instance recorded and
  the rest with no rows.
- Carry the infrastructure failure to the top of the summary and print it, so it cannot read as a
  model that resolved nothing.

**Non-Goals:**

- Changing the product (C#) or the session format. Lunate already ends the run on a 401/402 without
  retrying; the harness is what mislabels it.
- Retrying the provider, inserting a wait until a quota resets, or resuming a run later.
- The doc-search eval harness, which has its own cap and its own card.
- Predicting spend: the pre-flight compares what the provider states with the cap; it does not price
  the sample.

## Decisions

- **The pre-flight is a host-side request, not a container probe.** It runs in
  `swebench_run.main` before `run_arm`, next to the collector and semantic-search preflights: it owns
  the run's cap and the loop being guarded, and it must run before an image is pulled. It is one
  `GET` per distinct provider with the arm's credential, through a `fetch` seam.
- **Endpoints are run-definition data.** `eval/swebench/run.json` gains `providerBalance`, mapping a
  provider preset id to `{url, kind}`: `openrouter` → `.../api/v1/credits` (`credits`) and
  `opencode-go` → `.../inference/go/v1/usage` (`quota`). The harness therefore names the card's two
  endpoints in the same place it names every other arm fact, a test config points the same field at
  a local HTTP stub, and no test touches a live endpoint. Alternative rejected: hard-coding the URLs
  in the module, which leaves the only test seam a network call.
- **Unchecked is recorded, not assumed.** No endpoint for the provider, or no credential in the
  environment → a record with `checked: false` and the reason; the adapter's own preflight still
  names a missing credential. A configured endpoint that fails to answer → refuse, because a run
  that cannot certify the balance is exactly the run the card is about.
- **Dollars when stated, quota otherwise.** `credits` parses `total_credits - total_usage` (or a
  stated `remaining`) into `remainingUsd` and compares it with the cap. `quota` parses the rolling,
  weekly and monthly windows for a percent and `resetsAt`; the binding window is the one with the
  least remaining. A percent cannot be compared with a dollar cap, so an exhausted window (no
  remaining percent) refuses and the record says the comparison was not possible; a window that
  states money is compared like a balance. Alternative rejected: inventing a plan value in dollars to
  scale the percent, which would compare two unrelated numbers.
- **Classification reads the evidence the adapter already keeps.** `swebench_infra.instance_infra_failure`
  scans `run_error` events in `trajectory.jsonl` and `lunate: Run failed:` lines in `lunate.log` for
  `HTTP 401`, `HTTP 402` or a provider quota/billing phrase. It never scans tool output or the whole
  log, so a test suite's own 402 text cannot stop a run. `auth` for 401, `billing` for 402 and quota.
  Rate limits stay untouched: 429 is a transient the product retries.
- **The row, the arm and the summary each carry the failure.** The adapter records `infraFailure` on
  its instance record and stops its own selection; `read_lunate_row` copies it (or classifies when a
  run was written by an older adapter) and replaces `exit 1`/`empty patch` with the infrastructure
  reason; `run_arm` stops after that instance, marks the arm, keeps `short_sample`'s attempted count
  and lifts the first failure into the arm file; `merge` lifts it to the summary's top level; the
  renderer prints it. The short-arm rule is unchanged and still fires, so an infra failure is both
  the specific cause and a short arm, never a complete comparison.
- **`remaining` is the pre-flight's number.** The summary carries what the run read before spending
  (the card's `$2.46` is exactly that number). A second request after the wall is not made: it can
  fail for its own reasons and would not be a pre-spend fact.
- **Exit 1.** A run that stopped on infrastructure is a completed-but-failed run, like a short arm;
  `2` stays the usage error.

## Risks / Trade-offs

- [A configured endpoint that is down blocks the run.] -> Intended: an unverifiable balance before
  spend is the defect this change removes. The message names the endpoint and the transport error, so
  the operator can fix reachability or remove the entry from their own definition.
- [An opencode-go percentage quota cannot be compared with the cap.] -> Refused only when exhausted,
  with the record saying so; the card's own wording ("remaining balance/quota") covers both, and the
  alternative would compare a percent with dollars.
- [A provider error message changes wording.] -> Detection names the status codes the card names plus
  a bounded phrase list; an unrecognised message leaves the row's current `exit 1` classification,
  so the run is only as precise as the provider's message.
- [A summary written before this change has no `infraFailure`.] -> The renderer tolerates the missing
  key and the committed summaries stay records, not re-rendered.

## Migration Plan

No data migration: `infraFailure`, the balance record and `providerBalance` are additive to files the
harness writes and to the run definition. The committed run summaries are historical records and are
not rewritten.

## Open Questions

None. The change is confined to `scripts/eval/` and `eval/swebench/run.json`; it touches no product
boundary and needs no ADR.
