## 1. Tests first

- [x] 1.1 `EditToolTests` (or `EditMatchingTests`): a stale-read refusal carries the current lines
      around the target with their line numbers, and a retry built from that excerpt succeeds without
      a read in between; a stale read whose text resembles nothing keeps the re-read instruction.
- [x] 1.2 `EditMatchingTests`: a uniformly shifted block applies at tier 3 on a `.py`, `.yaml`, `.yml`
      and `Makefile`; a `.py` window whose trimmed lines equal `old_text` but whose offsets differ is
      not matched, and the refusal prints the closest candidate lines with their line numbers.
- [x] 1.3 `EditCorpusTests` corpus: replace the three `indent-refused-*` cases with applied cases,
      add the differently-nested `.py` refusal and the numbered closest region to the expected errors.
- [x] 1.4 `tests/scripts/test_swebench_phases.py` and `test_swebench_run.py`: a trajectory with a
      failed edit step reports `editSteps`/`failedEditSteps`; a step with a failed and a successful
      edit is not a failed edit step; the rendered report carries `1/4 (25.0%)` beside the arm's
      steps, and a mini-swe-agent arm reports `unknown`.

## 2. The edit tool

- [x] 2.1 `EditMatcher`: tier 3 takes a `uniform` flag; `FindIndentMatches` requires an identical
      leading-whitespace offset on every non-blank line of a whitespace-significant file's window.
- [x] 2.2 `EditTool`: attempt tier 3 for every file; move the line split above the stale-read check.
- [x] 2.3 `EditMatcher`: one numbered-excerpt helper in `read`'s line format; the not-found error uses
      it, and `StaleRead` composes the ledger's refusal with the located excerpt or the re-read ask.
- [x] 2.4 `ReadLedger.Refusal` states the fact; `WriteTool` adds its own re-read instruction so the
      write refusal reads as before in substance.
- [x] 2.5 `ReadLedger` licences the excerpt it hands out (`RecordExcerpt`/`IsExcerptRetry`), so the
      retry over exactly those lines of that file version applies while any other stale edit is still
      refused; `EditStaleReadTests` pins the licence's bounds and its expiry.

## 3. The report metric

- [x] 3.1 `swebench_phases`: a step records its edit calls and failed edit calls; the totals expose
      `editSteps` and `failedEditSteps`.
- [x] 3.2 `swebench_run_support`: `trajectory_totals` matches `tool_call_result` errors to their
      `tool_call_start`; `summarize_arm` sums the pair or reports both as unknown.
- [x] 3.3 `swebench_run.read_lunate_row` carries the pair; the arm table gains a `Failed edits`
      column printing `<failed>/<total> (<pct>%)` or `unknown`.

## 4. Docs and gates

- [x] 4.1 `docs/dev/guide.md`: the forgiving-edit guardrails (no tier-3 refusal, uniform-offset rule,
      numbered closest region) and the edit-corpus case table.
- [x] 4.2 `eval/README.md`: the failed-edit rate — where it comes from, how a step counts, and that
      an arm without a stream reports unknown.
- [x] 4.3 Run the touched test classes, `dotnet csharpier format .`, `openspec validate
      tolerant-edit-matching --strict`.
- [x] 4.4 Add `changes/<pr>.md`, then archive the change as the last commit.
- [x] 4.5 The next-run measurement and its rate are the maintainer's step, not this change's: the
      report prints the pair per arm, and no run data is committed here.

## 5. Review rework

- [x] 5.1 `EditStaleReadTests`: a stale, multiply-matching edit narrowed by `start_line` refuses
      with that match's excerpt and the retry over it applies there; a stale edit that stays
      ambiguous lists every match, hands out no excerpt and licenses nothing.
- [x] 5.2 `EditTool.StaleRefusal` takes the located target instead of a fresh `LocateTarget`, so the
      excerpt and the licence follow the match the edit selected; the ambiguity branch keeps the
      ambiguity via `EditMatcher.StaleAmbiguity`.
- [x] 5.3 The `Stale reads` delta carries both scenarios; the design records why `start_line`'s
      selection wins and why an ambiguous stale edit shows no candidate.
- [x] 5.4 Re-archive the change as the last commit after the rework.
