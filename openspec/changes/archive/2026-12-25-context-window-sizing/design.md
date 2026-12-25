## Context

Today `ToolOutput.DefaultSpillThresholdTokens` is 2,000, `AgentHarnessOptions.SpillThresholdTokens`
defaults to the same 2,000, `AgentSettings.SpillThresholdTokens` defaults to 2,000, and
`ReadTool` has fixed `DefaultLimit = MaxLimit = 2000`. `AgentHarness.Compaction.cs` already resolves
the model's context window from `ModelCatalog` for the compaction trigger, with a 128,000 fallback.
The two other sizes ignore it. Settings cannot distinguish "unset, use the derived value" from
"explicitly set to 2,000", so the derivation would always be masked.

```
Model/Catalog ──► one context-window lookup ──┬─► compaction trigger (128k fallback when unknown)
                                             ├─► derived spill threshold (2,000 floor, 16,000 cap)
                                             └─► derived read window (2,000 floor, 16,000 cap)
Settings overrides ──────────────────────────┴─► resolved run sizes ──► session run-sizes record ──► /session
```

## Goals / Non-Goals

**Goals:**

- One resolver for the model's known context window, shared by compaction and both derived sizes.
- A documented, testable formula with a floor matching today's numbers at 32k and a cap.
- Explicit settings overrides that win in both directions, for both sizes, including project-scope
  lowering only.
- Per-run visibility: the resolved window, spill threshold and read window are recorded on the
  session and printed by `/session`.

**Non-Goals:**

- Rebuilding compaction's trigger, keep-turns or 128,000-token unknown-window fallback.
- Changing the character cap (`output.toolResultLimit`), model routing, or the session file schema.
- Adding new tool contracts beyond stamping the resolved read window into `ToolContext`.

## Decisions

**Formula.** Let `floor = 2,000`, `baseline = 32,768`, `cap = 16,000`, `divisor = 16`:

`derived(window) = clamp(floor + max(0, window - baseline) / divisor, floor, cap)`, integer
division. Both sizes use it (spill threshold in estimated tokens, read window in lines). It yields
2,000 at 32,000 and 32,768 tokens, strictly increases with the window, reaches the cap well before
1M, and matches the card's "today's numbers as floor for a 32k model". Alternative: a raw
`window / 16` ratio — rejected because a 32,768-token model would resolve to 2,048 rather than the
current 2,000, breaking the no-behaviour-change promise at the 32k baseline. A separate ratio for
lines was rejected because the two sizes had the same 2,000 starting value and the card asks for one
documented floor and cap.

**Unknown or unmapped window.** The shared resolver returns `null`; compaction keeps its documented
128,000 fallback and the derived sizes use their 2,000 floor. This satisfies both "one place
resolves the window" and "an unknown window falls back to today's numbers rather than something
larger". Alternative: return 128,000 to sizing too — rejected because 128,000 would derive ~7,952
and grow tool output for a model whose window nobody declared (the same concern ADR-0033 records for
skills budgets).

**Explicit overrides.** `AgentHarnessOptions.SpillThresholdTokens` and `AgentSettings`' spill setting
become nullable (`null` = derive), and a matching `ReadWindowLines` pair is added; the settings key
is `output.readWindowLines` with `LUNATE_TOOL_READ_WINDOW`. The resolved run sizes derive only when
the override is null. Alternative: sentinel `0` — rejected because every existing setting validates
positive integers and `0` is a fragile hidden convention. A project file may lower either value
relative to the user's explicit override, or relative to the 2,000 floor when the user set none,
never raise it, keeping the repository's existing project-settings security rule.

**Read window at the tool boundary.** `ToolContext` gains `ReadWindowLines` (defaulting to 2,000
outside a run), stamped by the harness from the resolved run sizes; `ReadTool` uses it for both its
default and maximum limit. Alternative: derive inside `ReadTool` from `ToolContext.Model` — rejected
because the settings override would not reach the tool and the harness would not be the one resolver.

**Run record and summary.** At the start of each run, the harness writes a `run-sizes` prompt-section
entry when the resolved record differs from the last one (same dedupe rule as the meter-layer
record), so no session-format change occurs. The interactive `/session` report prints the latest
`run-sizes` line. Alternative: a new session entry kind — rejected because it would require a schema
bump and golden churn.

## Risks / Trade-offs

- A large-window model spills less often and reads more lines per call; that is the intended change,
  and every run records the resolved values so a report can attribute a difference.
- Changing `AgentHarnessOptions.SpillThresholdTokens` and adding `ToolContext.ReadWindowLines` changes
  the preview public surface; both are tracked in `PublicAPI.Unshipped.txt` and the packages make no
  stability promise before 1.0.
- A 32,768-token model is treated as the 32k baseline (2,000), whereas a 32,000-token catalog entry
  also lands on the floor; both keep today's behaviour.

## Migration Plan

No session or data migration. Existing settings that set a numeric value keep their exact value;
settings that omitted the key now derive from the model instead of silently fixing 2,000. Existing
sessions without a `run-sizes` entry simply show none until their next run records one.

## Open Questions

None. The sizing policy is a local product rule, not an architecture change; no in-force ADR is
superseded (ADR-0033's unknown-window rule for skills budgets stays unchanged).
