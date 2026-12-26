# agent-events Specification

## Purpose
Define the observable contract between the agent loop and its consumers (TUI, recorders, tests): a closed, sealed event set aligned with AG-UI, a non-blocking emission interface, and sequence rules that make malformed streams detectable. The loop (T-09) emits these events, the TUI (T-10) renders them, and fixtures replay them deterministically.

## Requirements

### Requirement: Closed event set aligned with AG-UI

`Lunate.Agent` SHALL define `AgentEvent` as a closed, sealed set of records matching the guide's event table: `RunStarted`, `RunFinished(stopReason)`, `RunError`, `TextMessageStart`, `TextMessageContent`, `TextMessageEnd`, `ReasoningStart`, `ReasoningMessageContent`, `ReasoningEnd`, `ToolCallStart`, `ToolCallArgs`, `ToolCallEnd`, `ToolCallResult` (with UI-only `Details`), plus extension events (`ApprovalRequested`, `UsageUpdated`, `Retrying`, `CompactionApplied`, `StepLimitReached`, `CostLimitReached`, `TimeLimitReached`, `ModelRouted`) deriving from a common extension base. Reasoning content SHALL be bracketed by `ReasoningStart`/`ReasoningEnd` per reasoning message, with `ReasoningMessageContent` carrying text fragments in arrival order and its own run-unique message id. Every event SHALL carry a run id. Child-run events forwarded onto a parent run's stream SHALL keep their own run id and session id and SHALL carry `ParentRunId` set to the parent run id; consumers of a stream SHALL scope events by run id and SHALL NOT assume a single run per stream. `RunFinished.StopReason` SHALL use the documented vocabulary: `stop` for a turn that finished normally, `cancelled` for a run cancelled through its token, `step_limit` for a run that reached `MaxSteps`, `cost_limit` for a run that reached its cost limit, `time_limit` for a run that reached its wall-clock limit, `length` for a turn the model's token limit cut off, and `token_limit` for a run that stopped because its configured token budget was exhausted before a model call; the loop maps the final turn's model finish reason accordingly (`length` → `length`, any other value → `stop`). The loop SHALL emit `Retrying` before each retry attempt and `UsageUpdated` when the provider reports usage; `UsageUpdated` SHALL carry the model id the usage belongs to (`ModelId` — the resolved backend for routed calls, the requested model otherwise), and a call routed through a virtual model SHALL emit `ModelRouted(requestedModel, resolvedModel)` when the resolution happens. `CostLimitReached` SHALL carry the limit and the spend reached in US dollars. `TimeLimitReached` SHALL carry the limit and the elapsed run time reached.

`UsageUpdated` SHALL carry the provider's prompt-cache counts when the provider reports them: cache reads in `UsageDetails.CachedInputTokenCount` and cache creations in `UsageDetails.AdditionalCounts["CacheCreationInputTokens"]`; a count the provider omits SHALL stay absent, never reported as zero.

#### Scenario: Set is closed and union-ready
- **GIVEN** the event types
- **WHEN** the public surface is inspected
- **THEN** every concrete event type is sealed and no event type is an interface

#### Scenario: Extension events are distinguishable
- **GIVEN** an extension event such as `ApprovalRequested`
- **WHEN** a consumer inspects it
- **THEN** it is identifiable as an extension without naming every extension type

#### Scenario: A length cut-off is reported as length
- **GIVEN** a final turn whose model finish reason is `length`
- **WHEN** the run ends
- **THEN** `RunFinished` carries the `length` stop reason

#### Scenario: Forwarded child events are attributable
- **GIVEN** a child run's events forwarded onto its parent's stream
- **WHEN** a consumer reads them
- **THEN** each carries the child's run id and session id with `ParentRunId` naming the parent run, so a run-scoped consumer can never confuse the two runs

#### Scenario: Routed calls are attributable
- **GIVEN** a call routed through a virtual model to a backend
- **WHEN** the call runs
- **THEN** `ModelRouted` names the requested and the resolved model ids, and the usage event for that call carries the resolved model id

#### Scenario: Reasoning streams are bracketed

- **GIVEN** a run whose model streams reasoning content
- **WHEN** the run's events are read
- **THEN** `ReasoningStart` opens once, `ReasoningMessageContent` fragments follow in order and `ReasoningEnd` closes the span

#### Scenario: Reasoning precedes text without interleaving

- **GIVEN** a model that streams a reasoning span and then a text message
- **WHEN** the run's events are read
- **THEN** the reasoning bracket closes before the text bracket opens, and no content event interleaves inside the other bracket

#### Scenario: A limit end names the limit and the reached value

- **GIVEN** a run that reaches its cost or wall-clock limit
- **WHEN** the terminal events are read
- **THEN** the matching limit event carries the limit and the spend or elapsed time reached, and `RunFinished` carries `cost_limit` or `time_limit`

### Requirement: Event emission interface
`IAgentEvents` SHALL provide `Emit(AgentEvent)`. A channel-backed implementation SHALL expose emitted events as an `IAsyncEnumerable` for the harness boundary; tests SHALL use a recording implementation.

#### Scenario: Channel emission preserves order
- **GIVEN** events emitted through the channel implementation
- **WHEN** they are read as an async stream
- **THEN** they arrive in emission order and the stream completes when completed

### Requirement: Event sequence rules
The event stream SHALL obey: a run begins with exactly one `RunStarted`; exactly one terminal event (`RunFinished` or `RunError`) ends it — cancellation included, ending with `RunFinished(cancelled)`; text content events are bracketed by `TextMessageStart`/`TextMessageEnd` per message, including when the provider fails mid-message; reasoning content events are bracketed by `ReasoningStart`/`ReasoningEnd` per reasoning message, including when the provider fails mid-message; tool events follow start → args → end → result per call id; no event follows the terminal event; every event carries the run's id. Violations SHALL be detectable by a validator used in tests, including messages still open at the terminal event (text or reasoning), tool calls that never reached a result, and events with a foreign run id.

#### Scenario: Valid sequence passes
- **GIVEN** a well-formed run sequence
- **WHEN** it is validated
- **THEN** no violations are reported

#### Scenario: Broken sequences are rejected
- **GIVEN** a sequence with a missing start, an unbracketed message or an event after the terminal event
- **WHEN** it is validated
- **THEN** each violation is reported with the offending event

#### Scenario: Unclosed state at the terminal event is reported
- **GIVEN** a sequence whose terminal event arrives with an open text message, an open reasoning message, a tool call without a result, or an event from a different run
- **WHEN** it is validated
- **THEN** each violation is reported with the offending event

### Requirement: Event identity and source
Every `AgentEvent` SHALL carry optional `SessionId`, `ParentRunId`, `Timestamp` and `Source` (default `"core"`) as init properties on the base record, and the four tool events SHALL carry an optional `ParentToolCallId`. The event channel SHALL stamp `SessionId` on every event of a run that has a session attached. The event channel SHALL also stamp `Timestamp` on every event it emits, from the run's `TimeProvider` converted to UTC, and SHALL keep the timestamps it emits non-decreasing even if the clock steps backwards or buffered events are replayed. Nested call ids SHALL read `"<parent>/<n>"` with `n` a per-run counter, culture-invariant.

#### Scenario: A session-attached run stamps every event
- **GIVEN** a harness run with a session attached
- **WHEN** any event is emitted
- **THEN** it carries the session id; a detached run leaves it null

#### Scenario: Nested calls carry their parent id
- **GIVEN** a nested tool call executed through `ToolContext.ExecuteToolAsync`
- **WHEN** its tool events are emitted
- **THEN** they carry the nested call id (`<parent>/<n>`) and the parent call id

#### Scenario: Every emitted event carries a non-decreasing UTC timestamp
- **GIVEN** a harness run emitting events on an injected clock
- **WHEN** the events are read
- **THEN** every event carries a non-null UTC timestamp and no event's timestamp is earlier than the event before it

#### Scenario: A backwards clock step does not move a later event earlier
- **GIVEN** an event channel whose clock returns an earlier instant after a later one
- **WHEN** two events are emitted in order
- **THEN** the second event's timestamp is not earlier than the first event's timestamp

### Requirement: Tool progress events
A `ToolProgressUpdate` event SHALL carry run id, call id and message, and SHALL be emitted when a tool reports progress through `ToolContext.Progress`.

#### Scenario: A tool reporting progress emits the event
- **GIVEN** a tool that calls `ctx.Progress` with a message
- **WHEN** it runs
- **THEN** a `ToolProgressUpdate` with the current call id and the message is emitted

### Requirement: Unknown event kinds are ignored
Consumers of the event stream SHALL ignore event kinds they do not know (including extension events) without failing.

#### Scenario: An unknown kind passes through unharmed
- **GIVEN** an event of a kind a consumer does not handle
- **WHEN** the consumer processes the stream
- **THEN** it ignores the event and continues

### Requirement: SteeringInjected event

A steering message that the loop injects into the running history SHALL be announced as `SteeringInjected` on the run's event stream, carrying the run id and the id of the appended session entry (null when no session is attached). It SHALL travel the same ordered emission path as every other event of the run.

#### Scenario: One event per injected message, in order

- **GIVEN** a run with two queued steering messages
- **WHEN** the loop drains them before a model request
- **THEN** two `SteeringInjected` events are emitted in queue order, after the batch's tool events and before the next model-call events

### Requirement: The closed event set is a union

`AgentEvent` SHALL be a C# 15 `union` over the sealed event records, and `ExtensionEvent` SHALL be a
union over the extension half of them, so the set of event kinds is fixed at compile time. No
assembly outside `Lunate.Contracts` SHALL be able to declare an event kind, and a `switch` over an
`AgentEvent` that does not cover the set and carries no `_` arm SHALL fail the build (`CS8509` is an
error in this repository).

The stamped state the channel writes — `SessionId`, `ParentRunId`, `Timestamp` and `Source` — SHALL
stay on the `AgentEventBase` record the cases derive from, because a union declaration may not carry
instance state; the union SHALL expose it, and its `Kind`, as properties so reading an event does not
change. The event JSON projection SHALL add the stamped `timestamp` field and otherwise stay
unchanged, the ACP projection SHALL be unchanged, and the event's record equality SHALL be preserved.
Adding an event kind SHALL be a contract change: it moves the API version and carries a version note
for extension authors, because a consumer's exhaustive switch is what makes the set useful.
[`adr/0043-contract-unions.md`](../../../adr/0043-contract-unions.md) records the shape and
supersedes [`adr/0042-contract-closed-sets.md`](../../../adr/0042-contract-closed-sets.md).

#### Scenario: The event roots are unions over the contract's kinds

- **GIVEN** the contract assembly
- **WHEN** `AgentEvent` and `ExtensionEvent` are inspected
- **THEN** both are unions whose case set is exactly the sealed event records the assembly declares

#### Scenario: A consumer's switch is checked for completeness

- **GIVEN** a `switch` over `AgentEvent` that covers every declared kind
- **WHEN** it is compiled
- **THEN** it compiles without a `_` arm, and a switch that misses a kind and has no `_` arm fails
  the build

#### Scenario: An unknown kind is handled by a declared arm

- **GIVEN** a consumer that handles a subset of the declared kinds
- **WHEN** it processes the stream
- **THEN** a `_` arm ignores the kinds it does not handle and the stream continues, and no kind
  outside the contract exists to reach it

#### Scenario: Reading an event is unchanged

- **GIVEN** an event the channel stamped a session id and timestamp onto
- **WHEN** a consumer reads `RunId`, `SessionId`, `ParentRunId`, `Source`, `Timestamp` or `Kind`
- **THEN** it sees the record's values, and two equal records compare equal

### Requirement: Todo update event

The event set SHALL include a `TodoUpdated` extension event carrying the run id and the complete todo list. Each item SHALL carry its text and one status from the closed set `pending`, `in_progress` and `done`. The event SHALL be a member of both `AgentEvent` and `ExtensionEvent`, SHALL carry the same stamped session, parent-run and source fields as every other event, and SHALL be emitted once for each successful `todo` call before that call's `ToolCallResult`. Consumers that do not know the event SHALL ignore it through their declared fallback arm, as the closed-set rule already requires.

#### Scenario: The event carries the complete list

- **GIVEN** a successful `todo` call with three items
- **WHEN** the event stream is read
- **THEN** exactly one `TodoUpdated` event appears with all three items in call order and their statuses

#### Scenario: The event is part of the extension set

- **GIVEN** a `TodoUpdated` record
- **WHEN** it is folded into `ExtensionEvent` and then `AgentEvent`
- **THEN** both carry the record, its run id and its stamped session id

#### Scenario: Consumers without a todo view keep working

- **GIVEN** a consumer whose event switch handles a subset of the declared kinds
- **WHEN** a `TodoUpdated` event arrives
- **THEN** its declared fallback arm ignores the event and the stream continues

### Requirement: Image description event

The event set SHALL include an `ImageDescribed` core event announcing that a vision profile replaced
a request image for a chat model that cannot see it. The event SHALL carry the run id, the image's
exact `[image <width>x<height>]` placeholder, the description, the profile name that produced it and
the resolved model id. It SHALL be a member of `AgentEvent` (not `ExtensionEvent`), SHALL carry the
same stamped session, parent-run and source fields as every other event, and SHALL be emitted once
per description before the chat request that carries it. It SHALL project to the `--json` and wire
kind `image_described` with the fields `placeholder`, `description`, `profile` and `modelId`.
Consumers that do not know the event SHALL ignore it through their declared fallback arm, as the
closed-set rule already requires. Adding the case SHALL move the contract API version and carry an
extension-author version note.

#### Scenario: The event names what replaced the image

- **GIVEN** a text-only chat model and a vision profile named `sight` whose model returns `A red square.` for a 2x3 image
- **WHEN** the fallback describes the image
- **THEN** one `ImageDescribed` event carries `[image 2x3]`, `A red square.`, `sight` and its model id

#### Scenario: The event folds into any run's stream

- **GIVEN** an `ImageDescribed` record
- **WHEN** it is emitted on a session-attached run's stream
- **THEN** it arrives as an `AgentEvent` carrying its run id and the stamped session id, and it is not an `ExtensionEvent`

#### Scenario: Consumers without an image view keep working

- **GIVEN** a consumer whose event switch handles a subset of the declared kinds
- **WHEN** an `ImageDescribed` event arrives
- **THEN** its declared fallback arm ignores the event and the stream continues
