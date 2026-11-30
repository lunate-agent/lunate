## Context

Print mode composes everything before the run exists: settings, catalog, providers, session, skills,
MCP servers, the extension host and the tool registry. Warnings raised in that window go through
`IUserInteraction.Notify` and reach stderr only (`PrintUserInteraction`). The `--json` stream, by
contrast, is written from the harness's `AgentEvent` stream inside `RunAsync`, so nothing emitted
before the run can appear there. #1079 exposed the consequence: the SWE-bench adapter keeps only
`--json` stdout as `trajectory.jsonl`, so a `tools.extra` entry dropped by an un-bindable
`usages.embeddings` profile left no trace at all, and the arm silently measured the tool-off set.

The contract's event set is a closed C# 15 union (`AgentEvent`, ADR-0043) whose every case carries a
run id. A warning raised before a run starts has no run id, so making it an event kind would mean
either a synthetic run id — breaking the "every event belongs to a run, a run begins with
`RunStarted`" rule — or a contract change for a line that is not about a run. The print-mode stream
is the right owner: it is the frontend's own output, and the wire vocabulary stays untouched.

```
┌───────────────────────────── Lunate.Coding (print mode) ─────────────────────────────┐
│                                                                                      │
│  settings / providers / skills / MCP / tools          AgentHarness                    │
│            │                                              │                          │
│            │ notices (Notify)                             │ AgentEvent               │
│            ▼                                              ▼                          │
│   ┌──────────────────────┐                        ┌────────────────────┐              │
│   │ PrintUserInteraction │                        │ PrintEventJson     │              │
│   │  stderr line         │                        │  event JSON lines  │              │
│   └───────┬──────────────┘                        └─────────┬──────────┘              │
│           │ warning, before the run starts                 │                         │
│           ▼                                                ▼                         │
│   ┌──────────────────────┐                          stdout (--json)                  │
│   │ PrintStartupWarnings │──── {"type":"warning"} ─────────┘                         │
│   │ (open until started) │                                                           │
│   └──────────────────────┘                                                           │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

Assumptions: the stream's readers tolerate an extra line kind (the adapter writes stdout verbatim
and parses per line); an extension subscribes to `AgentEvent` kinds only, so a host notice line is
outside its vocabulary by construction.

## Goals / Non-Goals

Goals:

- A machine consumer of `-p --json` sees every startup warning a person sees on stderr.
- A tool named explicitly through `tools.extra` (or its two override levers) that cannot be offered
  fails the startup with the reason, in print mode and in the interactive session.

Non-goals:

- A new `AgentEvent` kind, an extension-subscribable warning event, or an extension API version move.
- Changing how informational or error notices are presented.
- Changing the `usages.image` warning path: `generate_image` is enabled by a usage, not named in
  `tools.extra`, so an unusable image profile stays a warning beside a run that lacks the tool.
- Moving mid-run notices into the stream: their events (`retrying`, `step_limit_reached`, …) are
  already there.

## Decisions

1. **The startup warning line is a print-mode notice, not an event.**
   `PrintUserInteraction` keeps writing `lunate: <message>` to stderr and, while `--json` is on and
   the run has not started, also writes `{"type":"warning","message":"<message>"}` to stdout. It
   carries no `runId`/`sessionId`/`source`. Rejected: a `ConfigurationWarning` case in the
   `AgentEvent` union (no run id to stamp, contract/API version move, every consumer's switch
   touched, and the run-sequence rules would be violated); rejected: `RunError` (the run never
   started, and it is not an error in every case).

2. **Only `Warning` notices join the stream, and only before the run starts.** The card asks for
   warnings; info notices (admission lists, compaction) are not warnings, and an error notice either
   already has its `run_error` event or belongs to a run that never started. Closing the sink when
   the harness is ready keeps the stream free of duplicates for notices whose event is already
   there.

3. **The refusal lives in the embeddings resolver, and the factory propagates it.**
   `EmbeddingsUsage.TryResolve` becomes `EmbeddingsUsage.Resolve`, throwing
   `OptionalToolUnavailableException` with the message it used to warn with (now also naming the
   next step: fix the profile or remove the name). The factory's optional-tool step invokes the seam
   only when the name is enabled, so a run that never enables the tool still resolves nothing and
   stays silent. A seam that returns null (a test double, or a frontend that has already reported)
   still means "not offered" without an exception.

4. **Each frontend presents the refusal the way its users can act on it.** Print mode catches it
   around harness creation, notifies, and exits 2 — the same class as the other launch refusals
   (unknown `--tools` name, setup refusal, unpriced cost limit), all before any model request. The
   interactive session catches it inside its embeddings seam, notifies at `Error` level once, and
   keeps the session usable without the tool (settings changes need a restart anyway). ACP lets it
   fail `session/new`, because an editor session that silently lacks the configured tool would
   repeat the bug this card fixes.

5. **No session-format or wire change.** The failure happens before a harness exists, so nothing is
   recorded in the session and no golden fixture moves.

## Risks / Trade-offs

- [A reader that assumes every `--json` line is an `AgentEvent`] → documented as a host notice with
  no run id; the type name `warning` is not an event kind, and the line appears only before
  `run_started`.
- [A configuration that worked by accident now exits non-zero] → intended by the card; the message
  names both fixes, and the changelog fragment calls it out as breaking.
- [The interactive session keeps running without the tool after the error notice] → the user is
  told; the alternative (tearing the session down from composition) loses a transcript the user may
  want to keep. Recorded as an intent decision in the pull request.
- [ACP session/new now fails for such a configuration] → the same rule, and the editor gets the
  message instead of a silently reduced tool set.

## Migration Plan

No data migration. A user with `tools.extra: ["semantic_search"]` and no (or an un-bindable)
`usages.embeddings` gets exit 2 with the repair text on the next run; binding the profile or removing
the name restores it. The benchmark arm's prepared home is the intended first beneficiary.

## Open Questions

None that need a maintainer: the change deliberately stays out of the contract union, so no ADR-level
decision (loop, tool contract, protocol, dependency) is reopened.
