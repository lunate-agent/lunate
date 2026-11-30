## Why

A startup configuration warning in `lunate -p --json` reaches nobody: the run's stream carries only
run events, and the benchmark adapter's `-p --json` runs are read as a trajectory, so #1079's
`semantic_search` arm ran with `tools.extra` naming a tool whose embeddings profile could not bind
and recorded nothing about it across three runs and 70+ sessions. A tool the user named explicitly
is a request, not a note: an un-honourable request must fail the startup loudly and visibly, on
stderr for the person and in the stream for the machine.

## What Changes

- With `--json`, every startup warning print mode emits is written to the event stream as one
  `warning` line **and** to stderr, so the trajectory an adapter keeps and the terminal line a
  person reads say the same thing. The line is a host notice, not a run event: it can appear before
  `run_started` and carries no `runId`.
- A tool named explicitly in `tools.extra` (or `LUNATE_EXTRA_TOOLS` / `--extra-tools`) that cannot be
  offered — `semantic_search` without a bindable `usages.embeddings` profile — **fails startup**
  instead of the run continuing without it: print mode exits 2 with the embeddings-profile message on
  stderr (and, with `--json`, in the stream), and the interactive session presents the same message
  as an error notice and refuses the startup rather than composing without the tool.
- Tests cover the healthy path (no warning, tool offered), the JSON failed-startup path (non-zero
  exit, `warning` line **and** stderr line) and the interactive refusal (error notice, no run).
- `docs/json-events.md`, `docs/print.md`, `docs/settings.md`, `docs/cli.md` and `docs/dev/guide.md`
  describe the `warning` line and the failed-startup rule.

**BREAKING**: a configuration that names `semantic_search` without a resolvable `usages.embeddings`
profile now exits non-zero instead of running the tool set silently reduced.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `print-mode`: the `--json` stream carries a `warning` line for every startup warning, and an
  explicitly enabled optional tool that cannot be offered is a startup refusal with a documented
  exit code.
- `semantic-search`: an enabled `semantic_search` whose `embeddings` usage does not resolve is no
  longer a notice beside a run that lacks the tool — it is a startup failure naming the reason.

## Impact

- `src/Lunate.Coding`: the print-mode notice sink and its stream projection, the optional-tool
  factory, the embeddings usage resolver, the three frontends' seams (print, interactive, ACP) and
  the exception that carries the refusal.
- `src/Lunate.Extensibility.Remote`: unchanged — the closed `AgentEvent` union and its wire
  vocabulary stay as they are; the `warning` line is a print-mode notice, not an event kind.
- Docs and the changelog fragment. No new NuGet package, no session-schema change, no golden-session
  change.
