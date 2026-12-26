## MODIFIED Requirements

### Requirement: Turn semantics
A turn SHALL: append the user message and emit `RunStarted`; build the request from the optional system prompt, the history and the registry's tool declarations; stream text as events; treat function calls as complete (the factory pipeline's accumulator; the harness expects a pipeline-wrapped client); append the assistant message; with no calls, emit `RunFinished` with the mapped stop reason. With calls, each call SHALL emit `ToolCallStart` and `ToolCallArgs` (the complete arguments JSON, or the repaired arguments JSON when malformed arguments were repaired, or the raw argument text when repair failed) before the tool runs, then after the tool has executed — or the call has been denied, refused as unknown, repaired into an error, or cancelled — emit `ToolCallEnd` and then `ToolCallResult`, or for arguments that cannot be repaired emit `ToolCallEnd` and the error `ToolCallResult` — appending the tool message in both cases — and the loop SHALL continue until a model answer has no calls or the run's step ceiling is reached. The step ceiling SHALL resolve from the `maxSteps` setting (a positive integer, default 50), overridden for the invocation by `--max-steps <n>`; a value that is not a positive integer SHALL be refused at launch, and the harness SHALL refuse a step ceiling below 1 at construction. Transient provider failures SHALL retry up to the configured limit with backoff, emitting `Retrying` per attempt, before the turn fails; only attempts that emitted no events retry. Provider usage reports SHALL emit `UsageUpdated`. When a session is attached to the harness options, every message the loop appends to the history SHALL also be appended to the session — the user message, each assistant message with model and usage when known, and each tool result including repaired synthetic ones; a resumed session SHALL seed the history before the run.

#### Scenario: One tool call then a final answer
- **GIVEN** a scripted provider that calls a tool once and then answers
- **WHEN** the run executes
- **THEN** the tool events bracket the execution, the tool message enters the history, and the run ends with `RunFinished(stop)`

#### Scenario: A tool call's end follows its execution
- **GIVEN** a scripted tool that emits a progress event while running
- **WHEN** the run executes
- **THEN** `ToolCallStart` and `ToolCallArgs` precede the body, the body's progress event precedes `ToolCallEnd`, and `ToolCallEnd` precedes `ToolCallResult`

#### Scenario: A cancelled or refused call still emits its end before its result
- **GIVEN** a tool call that is denied, unknown, malformed or cancelled
- **WHEN** the loop finishes that call
- **THEN** the call emits `ToolCallEnd` before its synthetic or error `ToolCallResult`

#### Scenario: Step limit ends the run
- **GIVEN** a provider that keeps calling tools
- **WHEN** the run reaches its resolved step ceiling
- **THEN** `StepLimitReached` is emitted with that ceiling, followed by `RunFinished(step_limit)`

#### Scenario: The configured step ceiling replaces the default
- **GIVEN** a provider that keeps calling tools and a resolved step ceiling above 50
- **WHEN** the run executes
- **THEN** it passes 50 model calls and stops only at the configured ceiling, with `StepLimitReached` carrying that value and `RunFinished(step_limit)`

#### Scenario: A transient failure retries and succeeds
- **GIVEN** a provider that fails transiently once and then answers
- **WHEN** the run executes
- **THEN** `Retrying` is emitted for the attempt and the run ends with `RunFinished(stop)`

#### Scenario: Exhausted retries fail the run
- **GIVEN** a provider that keeps failing transiently
- **WHEN** the retry limit is exhausted
- **THEN** `RunError` ends the run with the provider's message

#### Scenario: A sessioned run mirrors the conversation
- **GIVEN** a harness with an attached session
- **WHEN** a scripted run with a tool call executes
- **THEN** the session file contains the user, assistant and tool message entries in order with the parent chain, and a resumed session's first request contains the loaded history

### Requirement: Parallel read-only tool batches

When one model turn returns more than one tool call and every call resolves to a core read-only tool
(`read`, `grep`, `find`, `ls`) or a network-read-only web tool (`web_search`, `web_fetch`), the loop
SHALL execute those tool bodies concurrently under one fixed concurrency cap. A call whose tool
declares `Concurrency = Sequential` SHALL keep the whole batch serial. A batch containing any other
tool — `write`, `edit`, `bash`, a mutating extension or MCP tool — SHALL stay serial and in the turn's
call order.

For a concurrent batch the loop SHALL emit `ToolCallStart` and `ToolCallArgs` for every call in the
turn's call order before the bodies run, and after the bodies complete SHALL emit each call's
`ToolCallEnd` and `ToolCallResult` in that same call order, so the event stream is deterministic and
every result carries its own call id. Events emitted by a batched tool body SHALL be attributed to
that call and replayed before that call's `ToolCallEnd` and result, in call order. History and session
messages SHALL be appended in the same call order.

Approval SHALL remain per call. A declined call SHALL become its own error result and SHALL NOT
cancel or decline its siblings. A failing, malformed or unknown call SHALL become its own error result;
the other calls in the batch SHALL still execute and report separately. Cancellation SHALL cancel the
whole batch and still leave a valid event stream and history.

#### Scenario: Independent reads finish faster than the serial path

- **GIVEN** a turn with four independent `read` calls whose tool bodies each wait the same short
  fixture delay
- **WHEN** the loop executes the batch concurrently
- **THEN** its wall time is below the sum of the four serial waits, and each result carries its own
  call id

#### Scenario: The event stream is deterministic

- **GIVEN** a turn with several read-only calls
- **WHEN** the same run is repeated
- **THEN** the calls' start/args events appear in call order before the bodies, their end and result
  events appear in the same call order after the bodies, and the event sequence validator reports no
  violation

#### Scenario: A batched call's end comes after its body
- **GIVEN** a batched read-only call whose body emits a progress event
- **WHEN** the batch completes
- **THEN** the call's progress event precedes its `ToolCallEnd`, and its `ToolCallEnd` precedes its `ToolCallResult`

#### Scenario: Approval stays per call and a decline is isolated

- **GIVEN** a read-only batch and an approver that declines one call and allows the others
- **WHEN** the batch executes
- **THEN** every call reaches its own result, the declined call is an error result, and the allowed
  calls still run

#### Scenario: A failing call does not cancel its siblings

- **GIVEN** a read-only batch whose first call throws or returns an error
- **WHEN** the batch executes
- **THEN** the first result is an error and every sibling still completes with its own result

#### Scenario: The concurrency cap is respected

- **GIVEN** more read-only calls in one turn than the cap
- **WHEN** the batch executes with bodies that record the number of calls in flight
- **THEN** the observed maximum never exceeds the constant cap and the remaining calls still complete

#### Scenario: A mixed batch stays serial

- **GIVEN** a turn with a read-only call beside a `write`, `edit` or `bash` call
- **WHEN** the loop processes the turn
- **THEN** the calls start and finish one at a time in call order, with no overlap

#### Scenario: Cancellation leaves a valid stream

- **GIVEN** a read-only batch in progress
- **WHEN** the run's token is cancelled
- **THEN** the batch stops, every started call has a result, the stream ends with
  `RunFinished(cancelled)`, and the next run sends a valid history
