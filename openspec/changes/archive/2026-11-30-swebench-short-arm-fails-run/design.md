## Context

The SWE-bench orchestrator (`scripts/eval/swebench_run.py`) runs one arm per tool, one instance at a
time, and writes a committed `summary.json` / `summary.md`. A Lunate arm's row comes from the
adapter's per-instance `run.json`; a mini-swe-agent arm's row comes from the baseline helper in
`scripts/eval/swebench_baseline.py`, which also runs the official evaluation once per instance and
therefore writes one `*.{run-id}.json` official report per instance, each with
`dataset_instances: 1`.

The run `fifty-instance-off-baseline` stopped its baseline arm after one instance (the instance was
unpriced, which the cost-cap requirement treats as the cap being reached) and still exited 0 with a
summary. The orchestrator had no notion of "this arm attempted fewer instances than the sample", and
the only place it read the per-instance official reports (`baseline_counts`) took the latest file
alone, so a count taken from that file could only ever be one.

Flow today (dynamic, baseline arm):

```
swebench_run.main
  -> run_arm(arm="baseline")
       -> for instance in subset:
            run_baseline_instance
              -> mini-extra swebench-single --instance <id>     (one instance per invocation)
              -> swebench.harness.run_evaluation --instance_ids <id>
                   writes <model>.baseline-<arm>-<instance>.json   (dataset_instances: 1)
              -> baseline_counts(baseline_root, run_id)            (reads the latest file only)
            row appended to rows_by_arm
            unpriced row -> unknown_spend -> stop the arm
       -> summarize_arm(rows)                                      (total = len(rows))
  -> merge() -> summary.json / summary.md
  -> return 0                                                      (no comparison with the sample)
```

## Goals / Non-Goals

**Goals:**

- An arm's counted total is the number of instances it attempted, aggregated across the instances it
  ran — never one per-instance official report's `dataset_instances`.
- A run where any arm attempted fewer instances than the selected sample exits nonzero and records
  that arm as failed in `summary.json` and `summary.md`.
- A complete run stays exit 0, and a `--limit` smoke run's sample is its own selection.

**Non-Goals:**

- Re-running the 50-instance baseline arm (Docker, official images and live credentials are on the
  maintainer's box; the card lists that as a maintainer step).
- Changing the product, the adapter, or the session format.
- Deciding whether a cap stop is a good outcome: it still stops the arm, as the cost-cap
  requirement says; this change only stops such a run from reading as green.

## Decisions

- **Aggregate the baseline's official reports by arm prefix, not by stem.** `baseline_counts` takes
  the per-arm prefix (`baseline-<arm-id>`) and sums every `*.<prefix>-*.json` in the baseline work
  root: `resolved_instances`, `unresolved_instances`, `dataset_instances` and the id lists, with the
  ids de-duplicated. The instance's resolved verdict still checks its own id in the aggregate, so the
  row is unchanged. Alternative rejected: reading the latest file (today's behaviour — cannot see an
  arm) and reading `official-results.json` (the baseline writes one per instance, not one per arm).
- **The arm's attempted count is its row count.** `summarize_arm` already derives `total` from the
  rows; the summary now also records `attempted` and the run's `sampleSize` explicitly, so a reader
  (and the renderer) can see the shortfall without recomputing it. The attempted count is the one the
  run observed itself, so no report file can shrink it.
- **One rule for both a standalone arm file and the merged summary.** A support helper
  `short_sample(arm, sample)` returns the reason or None; `run_arm` marks each arm with `failed` and
  `shortfall`, writes the arm-level `failed`/`shortArms`, and `merge` re-derives the same mark against
  the summary's `total`, so `--arm merge` on an old pair of arm files still fails honestly.
- **Exit 1, not 2.** `2` stays the usage-error code the orchestrator and the adapter already return
  for a missing flag/binary; a short run is a completed-but-failed run, so it exits 1.
- **Sample size is `len(subset)`.** `--limit` narrows the subset before the arms run, and the
  scenarios require a smoke run to be complete when every arm attempts the limited subset.
- **Rendered status is a trailing column.** `summary.md` gains a `Status` column
  (`complete` / `failed (1 of 50 instances)`) and a line naming the failed arms when the run failed.
  Appending keeps every existing column index (and the field notes that already index by position).

## Risks / Trade-offs

- [A run that legitimately stops on the cap is now a failed run.] -> That is intended: a cap stop
  before the sample is exhausted means the comparison is incomplete, and the card requires a nonzero
  exit. The summary still records the spend, the cap stop and per-arm rows, so the evidence survives.
- [An arm file written before this change has no `attempted` field.] -> `short_sample` falls back to
  the arm's `total`, which older summaries already record as the row count. The committed five-
  instance summary stays a record and is not re-rendered.
- [A not-started arm is not in the summary at all.] -> The `--arm baseline` invocation that refuses
  to start because the Lunate total is unknown keeps its current exit 0 (an existing test pins it);
  that path is a separate "not started" concern, not the short-arm case this card names.

## Migration Plan

No data migration: the fields are additive to a script-written JSON summary, and the committed
`eval/swebench/summary.json` is a historical record. Record the behaviour in `eval/README.md`; a
future run produces the new fields.

## Open Questions

None. No in-force ADR constrains how the harness reports a failed run; the change is contained in
`scripts/eval/` and touches no product boundary.
