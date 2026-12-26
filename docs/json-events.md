# Read the `--json` event stream

This page answers what `lunate -p --json` writes, and the short answer is one JSON object per line for
every event of the run, in arrival order: a stamped envelope (`type`, `runId`, `timestamp`,
`sessionId`, `parentRunId`, `source`) plus the fields of that event type.

## Stream one line per event

With `--json` every event of the run is written to stdout as one JSON object per line in arrival
order, reasoning events included, with the same stamped fields as the event records. Each line is
parseable on its own, so a consumer reads the stream as it arrives instead of waiting for the answer
`--json` replaces.

<!-- run: no needs a model request -->
```bash
lunate -p --json "list the files you changed" > events.jsonl
```

The `type` names of the run's events are also the vocabulary an extension declares in its manifest
`events` list (or `["*"]`), so what an extension watches is named the way `--json` names it; see
[the event stream](extensions/contributions/event-stream.md). A remote extension receives the same
object over the wire as an `event/<type>` notification; see
[the remote wire](extensions-remote.md#events).

Every run event carries `type`, `runId` and `timestamp`; `sessionId` is present when the run has a
session, `parentRunId` on a child run's events, and `source` only when it is not `core`. `timestamp`
is ISO-8601 UTC (`2026-11-10T09:00:00.0000000Z`, seven fractional digits), stamped on
the same clock as the session record and non-decreasing within the emitted stream, so a trajectory
is comparable with the session record without a conversion. The one line that is not a run event —
the startup `warning` below — carries `type`, `timestamp` and `message` and no run id. A consumer
scopes events by `runId` and never assumes one run per stream: a child run's events keep their own
ids.

Two example lines, the run's start and its finish:

```json
{"type":"run_started","runId":"run_1","timestamp":"2026-11-10T09:00:00.0000000Z","sessionId":"s_20261110-090000-ab12"}
{"type":"run_finished","runId":"run_1","timestamp":"2026-11-10T09:00:05.0000000Z","sessionId":"s_20261110-090000-ab12","stopReason":"stop"}
```

Diagnostics do not travel in the stream: they stay on stderr, exactly as in [print mode](print.md).
The one exception is a **startup warning** — a warning print mode emits while it composes the run,
before the first event. It is written to stderr like every other notice and, with `--json`, also to
the stream as one `{"type":"warning","timestamp":"…","message":"…"}` line, so an adapter that keeps
only stdout still records what a person would have read in the terminal.

```json
{"type":"warning","timestamp":"2026-11-10T09:00:00.0000000Z","message":"semantic_search is enabled in 'tools.extra' but …"}
```

That line is a host notice, not a run event: it appears before `run_started` and carries no `runId`,
`sessionId` or `source`, and it is not part of the event lexicon an extension subscribes to. A warning
whose event is already in the stream — a retry, a reached limit — stays a stderr line only, and so
does every informational or error notice.

| `type` | Fields | Meaning |
| --- | --- | --- |
| `warning` | `timestamp`, `message` | a startup warning, written before `run_started`; a host notice, not a run event |

## Know the event types

### Run lifecycle

| `type` | Fields | Meaning |
| --- | --- | --- |
| `run_started` | — | the run began |
| `run_finished` | `stopReason` | the run ended; see the vocabulary below |
| `run_error` | `message` | the run failed with this message |
| `retrying` | `attempt`, `reason` | a transient provider error is being retried |

`stopReason` is one of `stop` (finished normally), `cancelled`, `step_limit`, `cost_limit`,
`time_limit`, `length` (the model's token limit cut the turn off) or `token_limit`.

### Text and reasoning

| `type` | Fields |
| --- | --- |
| `text_message_start`, `text_message_end` | `messageId` |
| `text_message_content` | `messageId`, `text` |
| `reasoning_start`, `reasoning_end` | `messageId` |
| `reasoning_message_content` | `messageId`, `text` |

Reasoning fragments are bracketed by `reasoning_start` and `reasoning_end` per reasoning message, in
arrival order, like every other event.

### Tools

| `type` | Fields |
| --- | --- |
| `tool_call_start` | `callId`, `toolName`, optional `parentToolCallId` |
| `tool_call_args` | `callId`, `args` (the arguments JSON as a string — the repaired JSON when malformed arguments were repaired, else the raw fragment on failure), optional `parentToolCallId` |
| `tool_call_end` | `callId`, optional `parentToolCallId` |
| `tool_call_result` | `callId`, `output`, `isError`, optional `details`, optional `parentToolCallId` |
| `tool_progress_update` | `callId`, `message` |
| `tool_output_spill_failed` | `message` |
| `todo_updated` | `items` (each with `text` and `status`: `pending`, `in_progress` or `done`) |

`tool_call_start` and `tool_call_args` are emitted before the tool runs, `tool_call_end` after the
tool body has executed (or been refused, refused as unknown, failed to parse, or cancelled) and
before `tool_call_result`, so a call's duration is the difference between their timestamps.
`tool_call_result` carries the tool's detail record as a JSON element in `details` — for an edit, the
path, the line range, the match tier and the diff. A nested call id reads `<parent>/<n>`, so a
subagent's tool calls are distinguishable from the parent's. `todo_updated` carries the complete list
after each successful `todo` call, not a diff: a consumer can render it without replaying earlier
updates.

### Approvals and decisions

| `type` | Fields |
| --- | --- |
| `approval_requested` | `callId`, `toolName`, `args`, optional `workspaceRoot` |
| `decision_evaluated` | `questionId`, `modelId`, `method`, `answer`, `option`, `probability`, plus optional `distribution`, `confidence`, `confidenceThreshold`, `outcome`, `strategy`, `warning` |
| `decision_unavailable` | `questionId` |
| `decision_failed` | `questionId`, `modelId`, `reason` |
| `model_routed` | `requestedModel`, `resolvedModel` |
| `steering_injected` | optional `entryId` |
| `image_described` | `placeholder`, `description`, `profile`, `modelId` |

A decision event's extra fields are the ones [Decisions](decisions.md) describes; a run without a
decision profile emits none of the three decision types.

### Usage, limits and the window

| `type` | Fields |
| --- | --- |
| `usage_updated` | `usage`, optional `cacheReadTokens`, `cacheWriteTokens`, `modelId`, `costUsd` |
| `compaction_applied` | `replacedEntryIds`, `estimatedTokensAfter` |
| `step_limit_reached` | `maxSteps` |
| `cost_limit_reached` | `maxCostUsd`, `spendUsd` |
| `time_limit_reached` | `maxTimeSeconds`, `elapsedSeconds` |

`usage_updated` carries the provider's prompt-cache counts beside the unchanged `usage` object:
`cacheReadTokens` and `cacheWriteTokens`, each emitted only when the provider reported a positive
count. A reported zero is treated as unknown and omitted, so the two are never synthetic zeros.
`costUsd` is a number when the record's model is in the catalog and every token lane with a positive
count has a known price, and the field is absent for an unknown or unpriced model rather than `0`.
The model is resolved in the scope of the provider the run selected, so the wire id a provider echoes
on the record (`deepseek-v4.1-flash` for `opencode-go/deepseek-v4.1-flash`) prices as that provider's
entry even when another preset serves the same wire id; `modelId` on the line stays what the
provider reported. An id that still names no entry, or that stays ambiguous outside the selected
provider, keeps the field absent rather than guessing an entry. The extension wire carries the same
number: the host prices the record from the session catalog before it sends `event/usage_updated`, so
an observer's params are this line.

## Related

- [Run one prompt and exit](print.md) — the mode that writes this stream, and its exit codes
- [Decisions](decisions.md) — the profile behind the decision events
- [Run limits](usage.md#run-limits) — the limits the limit events report
- [Models and providers](models-and-providers.md) — the catalog that prices `costUsd`
