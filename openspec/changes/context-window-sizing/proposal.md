## Why

The tool-output spill threshold (2,000 estimated tokens) and the file-read window (2,000 lines) are
fixed numbers, so a 1M-context model receives the same tiny windows as a 32k model. Only the
compaction trigger already scales with the model's context window. Keeping the existing numbers as
the floor for a 32k model removes the waste on large-window models without changing today's small
model behaviour.

## What Changes

- Resolve the model's context window in one shared lookup (active model's declared window, else the
  configured catalog entry) used by compaction and the two derived sizes.
- Derive the spill threshold and the read window from that window with a documented formula: the
  current 2,000 is the floor at or below a 32,768-token window, each additional 16 tokens adds one
  unit (token for the spill threshold, line for the read window), and 16,000 is the cap. An unknown
  or unmapped window falls back to the 2,000 floor, never to a larger default.
- Let settings override both derived sizes in both directions: `output.spillThresholdTokens` keeps
  working (and its environment override), and `output.readWindowLines` is added with its
  environment override; a project file may lower, never raise, the effective value.
- Record the resolved context window, spill threshold and read window for each named-model run on the session
  (a `run-sizes` prompt-section entry) and print the latest record in the `/session` summary.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-tools`: the tool-output spill threshold derives from the model's context window, with a
  documented floor and cap, settings override and unknown-window fallback.
- `agent-files`: the `read` default and maximum line window derives from the model's context
  window, with the same floor, cap, settings override and unknown-window fallback.
- `agent-config`: the output settings resolve unset derived values and add `output.readWindowLines`
  plus its environment override; project limits may lower, never raise, either output size.
- `agent-sessions`: each run records its resolved context window, spill threshold and read window
  as a `run-sizes` entry, and `/session` prints the latest record without a model call.
- `agent-loop`: one shared context-window resolution feeds compaction and the two sizing values;
  unknown windows keep compaction's 128,000-token default while the sizes use their 2,000 floor.

## Impact

- `src/Lunate.Agent/Loop/` (new shared sizing resolver, harness options and compaction), `src/Lunate.Agent/Tools/ToolOutput.cs`,
  `src/Lunate.Contracts/Tools/ToolContext.cs` (new `ReadWindowLines`), `src/Lunate.Coding/Tools/ReadTool.cs`,
  `src/Lunate.Coding/Settings/` and `src/Lunate.Coding/settings-schema.json`, the three frontends'
  `/session` report.
- Public API additions/changes in `Lunate.Agent` (`AgentHarnessOptions`) and `Lunate.Contracts`
  (`ToolContext.ReadWindowLines`) recorded in their `PublicAPI.Unshipped.txt` files.
- No new package and no session format change: the run record rides the existing prompt-section entry.
- Docs: settings reference, environment variables, guide and usage.
