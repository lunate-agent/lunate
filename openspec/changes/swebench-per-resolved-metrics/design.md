## Context

`summarize_arm` in `scripts/eval/swebench_run_support.py` already produces an arm's resolved count,
spend total, step total and `costPerResolvedUsd`. The SWE-bench summary table renders the totals and
`$/resolved`, but not steps per resolved instance, and the card names the fields explicitly as
`spendPerResolved` and `stepsPerResolved`.

Infrastructure failures are excluded from an arm's resolved count but currently remain in its
spend and step totals. The new ratios must be computed over the same instance set that produced
the resolved count, so an infrastructure-failure row (including a zero-step no-session row) cannot
enter either numerator or denominator. The paired gate already handles sets with infrastructure
failures by naming the missing instances and suppressing the delta; this change preserves that.

## Goals / Non-Goals

**Goals:**

- Report `spendPerResolved` and `stepsPerResolved` in every per-arm row of `summary.json`.
- Render both ratios in `summary.md` beside the resolved count, spend and steps.
- Represent a ratio with zero resolved instances as undefined (`null` JSON, `undefined` markdown),
  never zero.
- Keep existing `costPerResolvedUsd` behavior and the gate's incomplete-set handling intact.

**Non-Goals:**

- Changing the SWE-bench gate rule, its McNemar calculation, or how infrastructure failures are
  classified.
- Rewriting historical committed run summaries.
- Changing cost-cap accounting or pricing.

## Decisions

- Compute the ratios in `summarize_arm` from rows filtered to exclude the infrastructure-failure
  instance ids already derived in that function, then divide by the same `resolved` count. This
  keeps both ratios on the same set and avoids relying on an unclassified caller.
- Also recompute the two fields during `merge` from each arm's `instances` when present, so a
  merged summary always carries the fields even when merging an older arm file.
- Keep `costPerResolvedUsd` for compatibility and populate it from the same `spendPerResolved`
  value. For markdown compatibility, an arm lacking `spendPerResolved` falls back to its old
  `costPerResolvedUsd`, while a present `null` renders `undefined`.
- Add a `Steps/resolved` column and keep the existing `$/resolved` column (rendering
  `spendPerResolved`) so existing published report formatting remains readable.
- Round JSON ratios to 6 decimal places like `costPerResolvedUsd`, and format markdown money with
  four decimals and steps per resolved with one decimal in invariant culture.

## Risks / Trade-offs

- An arm with a nonzero-spend infrastructure-failure row can have a `spendPerResolved` that differs
  from `spendUsd / resolved`; this is intentional because the card requires the same instance set
  that produced the resolved count. -> Document the rule in the spec and README, and test it.
- Existing historical arms lack the new JSON fields. -> `render_markdown` falls back for old rows,
  and `merge` derives the fields where rows are available; historical committed run files are not
  rewritten.

## Migration Plan

No migration is required. Newly generated arm files and merged summaries carry the two fields;
older arm files render and merge through the fallback/re-derivation paths.

## Open Questions

None.
