## 1. Tests first

- [x] 1.1 Add a test that `baseline_counts` sums every per-instance `*.<run-id>.json` of the arm's
      prefix (three reports of `dataset_instances: 1` total three, both ids carried) and ignores
      another arm's file.
- [x] 1.2 Add a test that a three-instance sample with an arm that attempted one instance exits
      nonzero through `swebench_run.main`, and that `summary.json` and `summary.md` record that arm as
      failed with its attempted and sample counts.
- [x] 1.3 Add a test that a run whose arms attempt every selected instance exits 0 and records no
      failed arm.
- [x] 1.4 Add a test that a `--limit` run is complete when every arm attempts the selected subset,
      because the sample is the selection.

## 2. Aggregated counts

- [x] 2.1 Make `baseline_counts` aggregate the arm's per-instance official reports by the
      `baseline-<arm>` prefix instead of reading the latest file alone.

## 3. Short-sample failure

- [x] 3.1 Add `short_sample(arm, sample)` to `swebench_run_support.py` and record each arm's
      `attempted`, `sampleSize`, `failed` and `shortfall` in `summarize_arm`/`run_arm`.
- [x] 3.2 Mark the arm-level run result with `failed` and `shortArms`, and make `merge` re-derive the
      arm failure against the summary's sample and record the run as failed.
- [x] 3.3 Render the arm `Status` column and a failed-run line in `summary.md`.
- [x] 3.4 Return exit code 1 from `main` when any arm in the invocation is short of the sample.

## 4. Docs and gates

- [x] 4.1 Document the arm-attempted count and the short-sample failure in `eval/README.md`.
- [x] 4.2 Run the touched test classes and `openspec validate swebench-short-arm-fails-run --strict`.
- [x] 4.3 Add the change line to `changes/<pr>.md` and archive the change as the last commit.
