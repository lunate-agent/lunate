## Why

From #1139's Lunate trajectories (25-instance overlap), 30 of 117 edit steps failed (26%): 13 refused
because the file had changed after the model's last read, 17 because `old_text` no longer matched
exactly. No step mixed a failure with a success, so every one of those failures cost a whole model
call and was retried in the next one — the tool spends steps it does not need to (#1146). The read
refusal is answered by a fact the tool already holds — the file as it is now — and the mismatch
refusal is answered by a tier the tool already has but withholds on exactly the files SWE-bench is
made of, Python.

## What Changes

- **A stale-read edit refusal carries the current excerpt, and the retry may use it.** When `edit`
  refuses because the file changed after the last read, the error names the lines the edit would
  touch as the file reads now, with their line numbers, so the model rebases `old_text` on them and
  retries instead of spending a `read` first. The retry applies when it is an exact match inside the
  excerpt it was shown, of the same file version — the licence covers those lines and nothing else,
  so an edit from stale memory elsewhere in the file is still refused. When nothing in the current
  file resembles `old_text`, the refusal keeps asking for a re-read. `write`'s refusal is unchanged
  in substance: it has no `old_text` to rebase, so it still tells the model to re-read.
- **The indent tier applies to whitespace-significant files** (`.py`, `.yaml`, `.yml`, `.mk`,
  `Makefile`) instead of being refused there, because that refusal is 17 of the 30 failures. To keep
  such an edit from landing in a *different* block, the tier there accepts a window only when the
  leading-whitespace offset is the same on every non-blank line — the window is a uniformly shifted
  copy of `old_text`, so nesting inside the block is untouched. A window whose internal indentation
  differs is not a match, and the refusal names the closest candidate lines.
- **A not-found edit error carries numbered candidate lines.** The closest region is printed with
  line numbers, matching the format `read` uses, so the retry needs no extra step to find it.
- **The benchmark report measures the failed-edit rate per arm.** The summary reads each Lunate row's
  own trajectory stream and prints, beside the arm's step totals, failed edit steps over edit steps —
  a step is a failed edit step when every `edit`/`write` call it issued returned an error. An arm
  whose rows carry no stream reports it as unknown, never as zero, exactly as the phase split does.
- **The measured run records the build it ran.** Each instance's evidence carries the binary's own
  `--version` text (`0.9.0+<commit>`) in `lunate-version.txt` and in that instance's `run.json` entry,
  so the measured rate names the build that produced it instead of being taken on trust.
- `docs/dev/guide.md`'s forgiving-edit table, the edit corpus and `eval/README.md` follow the new
  behaviour.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-files`: the `edit` matching tiers — tier 3 (`indent`) applies to whitespace-significant
  files when the block is a uniform re-indentation, the tier-3 refusal is gone, and a not-found error
  prints the closest region with line numbers.
- `agent-tools`: an `edit` stale-read refusal carries the current excerpt around the target with line
  numbers so the edit can be retried without a read step; `write`'s refusal still asks for a re-read.
- `benchmark-harness`: a summary reports each Lunate arm's failed-edit rate — failed edit steps over
  edit steps — beside its step totals, read from the same trajectory stream as the phase split, and
  reports it as unknown for an arm whose rows carry no stream; each instance's evidence records the
  build it ran.

## Impact

- `src/Lunate.Coding/Tools/EditMatcher.cs` — the uniform-offset indent tier, the numbered closest
  region and the stale-read excerpt.
- `src/Lunate.Coding/Tools/EditTool.cs` — the stale-read refusal composes the excerpt; tier 3 is
  always attempted.
- `src/Lunate.Agent/Tools/ReadLedger.cs` and `src/Lunate.Coding/Tools/WriteTool.cs` — the refusal
  states the fact, each tool names its own next step.
- `scripts/eval/swebench_phases.py`, `scripts/eval/swebench_run_support.py` and
  `scripts/eval/swebench_run.py` — the per-step edit-call outcomes and the per-arm failed-edit rate.
- `scripts/eval/swebench_execution.py` — the per-instance build record (`lunate-version.txt` and
  `run.json`'s `lunateVersion`).
- `tests/Lunate.Coding.Tests/Tools/EditMatchingTests.cs`, `EditToolTests.cs`, the edit corpus under
  `tests/fixtures/edit-corpus/`, `tests/scripts/test_swebench_phases.py`,
  `tests/scripts/test_swebench_run.py` and `tests/scripts/test_swebench_adapter.py`.
- Documentation: `docs/dev/guide.md` and `eval/README.md`.
- No public API change, no new package, no settings key.
- Measurement: the failed-edit rate is measured on the next run and committed at
  `eval/swebench/runs/1153-edit-rate/`. On four instances of `eval/swebench/frontier.json`'s
  27-instance subset (`astropy__astropy-12907`, `django__django-11095`, `django__django-11211`,
  `django__django-11477`), the new tool observed 3 failed edit steps over 20 edit steps (15.0%),
  against the 30 failed of 117 (26.0%) in the #1139 overlap this card cites. The run is four of the
  27 instances, not the full comparison, and the repeated measurements of those four moved over
  5/17, 6/28, 9/20 and 3/20 on model nondeterminism alone, so the sample sizes the rate and cannot
  resolve a difference of a few points; the baseline arm was not run because mini-swe-agent carries
  no edit stream and its rate would be `unknown`. Each instance records the build it ran — the
  binary's `--version` text in `lunate-version.txt` and `run.json`'s `lunateVersion` — and all four
  name `0.9.0+674addf5`, the commit the measured `linux-x64` binary was published from; the report,
  each instance's trajectory, patch and official result are committed beside the summary.
