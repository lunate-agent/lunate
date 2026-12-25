## MODIFIED Requirements

### Requirement: Turn semantics
A turn SHALL: append the user message and emit `RunStarted`; build the request from the optional system prompt, the history and the registry's tool declarations; stream text as events; treat function calls as complete (the factory pipeline's accumulator; the harness expects a pipeline-wrapped client); append the assistant message; with no calls, emit `RunFinished` with the mapped stop reason. With calls, each call SHALL emit `ToolCallStart`, `ToolCallArgs` (the complete arguments JSON, or the repaired arguments JSON when malformed arguments were repaired, or the raw argument text when repair failed), `ToolCallEnd`, then either execute the tool and emit `ToolCallResult` or, for arguments that cannot be repaired, emit an error `ToolCallResult` — appending the tool message in both cases — and the loop SHALL continue until a model answer has no calls or the run's step ceiling is reached. The step ceiling SHALL resolve from the `maxSteps` setting (a positive integer, default 50), overridden for the invocation by `--max-steps <n>`; a value that is not a positive integer SHALL be refused at launch, and the harness SHALL refuse a step ceiling below 1 at construction. Transient provider failures SHALL retry up to the configured limit with backoff, emitting `Retrying` per attempt, before the turn fails; only attempts that emitted no events retry. Provider usage reports SHALL emit `UsageUpdated`. When a session is attached to the harness options, every message the loop appends to the history SHALL also be appended to the session — the user message, each assistant message with model and usage when known, and each tool result including repaired synthetic ones; a resumed session SHALL seed the history before the run.

#### Scenario: One tool call then a final answer
- **GIVEN** a scripted provider that calls a tool once and then answers
- **WHEN** the run executes
- **THEN** the tool events bracket the execution, the tool message enters the history, and the run ends with `RunFinished(stop)`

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

### Requirement: Tool execution safety

Unknown tools, malformed arguments and exceptions from a tool SHALL become error results with instructing messages, never exceptions out of the stream. Malformed arguments SHALL be repaired before the strict parse only on the extracted balanced candidate object, never by re-typing the model's argument values: prose around a call, a code fence, trailing text after the object, single-quoted strings, unescaped newlines or other control characters inside a string and trailing commas SHALL be repaired, and a valid call SHALL be left byte-identical. When repair succeeds, `ToolCallArgs` SHALL carry the repaired arguments JSON, the assistant call in the history and session SHALL carry the same repaired arguments, and the tool SHALL execute with the parsed repaired arguments. Arguments that cannot be assembled or repaired — including a call still carrying a complete valid `$arguments` fragment that the accumulator did not assemble, or a failed assembly from the pipeline's accumulator or a raw streaming client — SHALL never reach a tool: `ToolCallArgs` SHALL carry the raw argument text when it exists, falling back to the failure message otherwise, and the result SHALL instruct the model to fix the arguments. An unrepairable call SHALL be returned to the model once, as the tool result, with the parse error and the raw fragment quoted back; a second unrepairable attempt for that call within the next model response SHALL fail clearly, naming the tool, the parse error and the offending fragment, without another retry invitation, and the failed call SHALL remain recorded as a tool result in the history and session. Each malformed call SHALL carry its own retry bound rather than one bound for the whole loop. Tool output SHALL be admitted by the context-admission path — masked, projected through an optional `FullOutput`, spilled over the token threshold and bounded to a pointer — before it enters the history; `Details` SHALL remain UI-only; a decline from the approver SHALL become an error result, and an approver that fails SHALL produce an approval-specific error result, not one blaming the tool. The approval seam SHALL carry the asking run (run id, parent run id, depth) so prompts can label a subagent as the asker, and "always this session" decisions SHALL apply across the whole run tree of the session. The event sink passed to tools SHALL accept only extension events; anything else SHALL be rejected and surface as a tool error.

#### Scenario: Tool failure keeps the history valid

- **GIVEN** a scripted tool that throws
- **WHEN** the run executes
- **THEN** the model receives an error result naming what failed, and the run can continue

#### Scenario: Unassembled arguments never reach a tool

- **GIVEN** a call whose arguments are raw fragments or failed to assemble, from the pipeline's accumulator or from a raw streaming client, and cannot be repaired
- **WHEN** the run executes
- **THEN** `ToolCallArgs` carries the raw argument text, no tool executes, and the model receives an instructing error result

#### Scenario: Broken argument shapes are repaired and executed

- **GIVEN** a call whose arguments are a JSON object with trailing text after it, a single-quoted object, an unescaped newline inside a string value, a call wrapped in prose, or a call inside a code fence
- **WHEN** the run executes through the production read path
- **THEN** the tool executes with the values from that object and the result is not an error

#### Scenario: A valid call is untouched by repair

- **GIVEN** a call whose arguments parse strictly as JSON
- **WHEN** the run executes
- **THEN** `ToolCallArgs` carries the same byte-identical arguments JSON, with no repair applied

#### Scenario: An unrepairable fragment is retried once

- **GIVEN** a call whose arguments cannot be repaired
- **WHEN** the model receives the error result and sends another malformed attempt
- **THEN** the first result carries the parse error and the raw fragment, the second attempt fails clearly with the tool name, parse error and offending fragment, the tool never ran, and the history keeps both failed tool results

#### Scenario: A repaired call is recorded as succeeded and an unrepaired call as failed

- **GIVEN** a repaired `edit` call and, on another run, an unrepairable `edit` call
- **WHEN** their step records are read
- **THEN** the repaired call's `ToolCallArgs` and history call carry the repaired JSON and its result is not an error, while the unrepairable call's result is an error naming the tool, parse error and fragment, so the failed-edit and step counts count them honestly

#### Scenario: Long output is bounded

- **GIVEN** a tool whose output exceeds the budget
- **WHEN** its result enters the history
- **THEN** the model-facing output carries the pointer and the full output stays out of the model's history

#### Scenario: Admission precedes the history

- **GIVEN** a tool result over the spill threshold
- **WHEN** the loop appends it
- **THEN** the `ToolCallResult` event, the history message and the session entry all carry the same masked pointer text, and none carries the pre-admission text

#### Scenario: Approver failure is reported as an approval error

- **GIVEN** an approver that throws
- **WHEN** the tool call is considered
- **THEN** the error result names the approval failure, not a tool failure

#### Scenario: Tools cannot emit loop events

- **GIVEN** a tool that emits a non-extension event through its context
- **WHEN** it runs
- **THEN** the emission is rejected and the tool call becomes an error result
