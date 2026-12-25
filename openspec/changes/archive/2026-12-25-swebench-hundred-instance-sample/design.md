## Context

`eval/swebench/instances.txt` pins the SWE-bench Verified subset every published run uses. Its
current 50 ids are indices 0, 10, …, 490 of the lexicographic Verified order; the #1154 paired
runs compared 27 of them. The overlay gate in `scripts/eval/swebench_run_support.py` already
computes the discordant sets (gained, lost) over the intersection of a paired on/off arm, and
suppresses the delta on an infrastructure failure, but it reports no significance test.

## Goals / Non-Goals

**Goals:**

- Pin 100 unique instances at `eval/swebench/instances.txt` from the stride rule, containing both
  prior source lists and reproducible from the committed official-id fixture.
- Report, per paired gate entry, the discordant gained/lost counts and a paired McNemar result over
  the instances both arms ran, in `summary.json` and `summary.md`.
- Name the instances omitted from a short arm's comparison in the report.
- Preserve the existing gate threshold and verdict wording.

**Non-Goals:**

- Changing the historical #1044/#1154 27-instance definitions or their reference line.
- Changing the gate rule or replacing its verdict with the p-value.
- Adding a statistical dependency or a product change.

## Decisions

- **Stride 5 is the same selection rule at the sample size.** Every 5th id of the 500-instance
  lexicographic Verified split yields exactly 100 unique ids, keeps every index multiple of 10 from
  the old 50, and therefore keeps all 27 instances of the #1154 runs. *Alternative:* append an
  arbitrary 50 ids; rejected because the sample stops being reproducible from the recorded rule.
- **McNemar uses exact binomial below 25 discordant pairs and continuity-corrected chi-square at 25
  or more.** Let b = gained and c = lost over the shared intersection. For b + c < 25 the
  two-sided p-value is `min(1, 2 * sum_{k=0..min(b,c)} C(b+c, k) / 2^(b+c))`. For b + c >= 25 the
  statistic is `(|b - c| - 1)^2 / (b + c)` and the p-value is the chi-square survival function with
  one degree of freedom. Zero discordant pairs returns p = 1. *Alternative:* always use the
  asymptotic test; rejected because small tables are where the gate operates and the exact test is
  correct there. The p-value is reported beside the verdict, never substituted for it.
- **The intersection is explicit data.** `print_overlay_gate` records the shared instance count,
  the discordant counts, the McNemar result and the omitted instances (with the arm that ran each)
  on every pair. The rendered gate table gains a McNemar column and per-pair detail line; omitted
  instances are named in the report. A pair refused for an infrastructure failure still reports no
  delta and no McNemar result.
- **A pair with omitted instances has no verdict.** A short arm with rows the other arm lacks is
  incomplete, matching the existing rule that a short or failed arm cannot pass the gate.

## Risks / Trade-offs

- [Exact and chi-square results differ in the tail] -> The method is recorded beside the result and
  documented in the report and spec, so a reader knows which branch produced the p-value.
- [The 100-instance sample raises run cost] -> The definition keeps its one cost cap; a capped run
  reports its shortfall as before. Historical run evidence is not rewritten.
- [Old committed run summaries have no McNemar field] -> Rendering tolerates an absent result and
  prints no McNemar line for a pair that carries none.

## Migration Plan

Replace the committed list and rule; existing summaries remain records. Rollback is reverting this
change's commits. No persisted format version changes; the new gate fields are additive.

## Open Questions

None.
