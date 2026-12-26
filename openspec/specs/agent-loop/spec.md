# agent-loop Specification

## Purpose
The agent loop contract: one run as an event stream (`AgentHarness.RunAsync`), the turn semantics between model calls and tool execution, safety inside the loop (instructing error results, truncation, the approval seam), and the run and tool spans that make a run inspectable.

## Requirements

### Requirement: Harness surface
`Lunate.Agent` SHALL expose the loop as `AgentHarness.RunAsync(userInput, ct)` returning `IAsyncEnumerable<AgentEvent>`. One run SHALL carry exactly one run id, every event of the run SHALL travel the same ordered emission path (tools included, through `ToolContext.Events`), and the stream SHALL complete when the run ends — including when it ends in an error or in cancellation. Runs on one harness SHALL be sequential: a second concurrent run SHALL fail with an actionable error, and abandoning the stream SHALL stop the run.

#### Scenario: Events arrive in order and the sequence is valid
- **GIVEN** a scripted provider with a text-only answer
- **WHEN** a run executes
- **THEN** the consumer reads `RunStarted`, text events and exactly one terminal event, in order, and the sequence passes the event sequence rules

#### Scenario: A failing provider still completes the stream
- **GIVEN** a provider that throws during the model call
- **WHEN** the run executes
- **THEN** `RunError` is emitted and the stream completes

#### Scenario: Cancellation ends with a terminal event
- **GIVEN** a run in progress
- **WHEN** the caller cancels the run's token
- **THEN** the stream delivers `RunFinished(cancelled)` and completes

#### Scenario: Abandoning the stream stops the run
- **GIVEN** a consumer that stops reading mid-run
- **WHEN** the enumerator is disposed
- **THEN** the run stops and no further model or tool calls happen

#### Scenario: Overlapping runs are rejected
- **GIVEN** a run already in progress on a harness
- **WHEN** `RunAsync` is called again
- **THEN** it fails with an actionable error naming the sequential-runs rule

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

### Requirement: Run and tool spans
The loop SHALL emit one run span (`invoke_agent`) per run and one child span (`execute_tool`) per tool execution, carrying the pinned OpenTelemetry GenAI attributes plus `lunate.tool.is_error`; model-call spans SHALL nest under the run span. Without a listener, no spans SHALL be produced.

#### Scenario: A replayed session produces nested spans
- **GIVEN** an in-memory exporter and a replayed session with a tool call
- **WHEN** the run executes
- **THEN** one run span exists with a nested model span and a nested tool span carrying the tool name and call id

### Requirement: Cancellation and history repair
When a run is cancelled or fails after the assistant message was appended, the loop SHALL repair the history before the run ends: every function call in the last assistant message without a result SHALL get a synthetic error result — "cancelled by the user" on cancellation, a failure note on the error path — so the next run on the harness sends a valid history. A call already in flight SHALL also emit a synthetic `ToolCallResult` event so the event sequence stays valid. Cancellation SHALL end with `RunFinished(cancelled)` once `RunStarted` was emitted.

#### Scenario: A run cancelled mid-tool leaves a valid history
- **GIVEN** a run cancelled while a tool is executing
- **WHEN** the next run starts
- **THEN** the provider receives the assistant message followed by one synthetic cancelled result per dangling call

#### Scenario: A failure with pending calls repairs defensively
- **GIVEN** a failure that escapes while calls are still pending (an invariant break; tool failures normally become error results)
- **WHEN** the run ends with `RunError`
- **THEN** every pending call has a synthetic failure result and the next run sends a valid history

### Requirement: Nested calls in the loop
The loop SHALL execute nested tool calls (through `ToolContext.ExecuteToolAsync`) on the same ordered path as top-level calls: same approval, same cancellation token, same event stream. Nested results SHALL NOT enter the conversation history — only the outer call's result does. The depth cap (`MaxNestedToolDepth`) and the exposure gate SHALL be enforced by the loop. User cancellation SHALL propagate out of nested calls; every other failure SHALL become an error result.

#### Scenario: Nested work leaves history to the outer call
- **GIVEN** a run where a tool makes nested calls
- **WHEN** the run completes
- **THEN** the history contains the outer call's single result and no nested entries

#### Scenario: Cancellation propagates through nesting
- **GIVEN** a run cancelled while a nested call is in flight
- **WHEN** the cancellation reaches the nested call
- **THEN** the run stops with the cancellation semantics of T-10 and the history stays valid

### Requirement: Compaction

The loop SHALL compact the request before a model call when the estimated request size passes 80% of the model's context window — estimated as `chars / 4`, corrected by the last reported input-token usage when available, and measured over the request as it will be sent (after masking, `FullOutput` projection, spill pointers and stale-read notices) — or when compaction is requested explicitly. Compaction SHALL summarize the history older than the kept tail (system prompt, AGENTS.md content, and the last N turns, N configurable, default 4) with the profile selected by the `compaction` usage. By default, `compaction` SHALL resolve to the active `chat` profile; a configured `fast` profile MAY be selected for compaction only as an explicit opt-in. It SHALL NOT implicitly use `fast` or any other profile. The summarization prompt SHALL be fixed and SHALL cover goal, decisions, files touched and open problems. A tool call SHALL never be split from its result — the tail boundary SHALL expand to pair boundaries. The session file SHALL keep the full history; compaction SHALL be recorded as a `compaction` entry (`summary`, `replaces` = the replaced entry ids); in-run compaction SHALL emit `CompactionApplied` with the run id, replaced entry ids and the estimated tokens after compaction (an explicitly requested out-of-run compaction records the entry and rebuilds history — there is no run to carry an event). The rebuilt request SHALL be the system prompt plus the summary plus the kept tail. Compactor failure SHALL leave the request unchanged and SHALL be reported (the next request may retry). When the selected profile's model window is unknown, a documented default SHALL apply and the run SHALL proceed. An image part SHALL count as `max(256, width × height / 750)` estimated tokens for the trigger, SHALL render as its `[image <w>x<h>]` placeholder in the summarization transcript, and SHALL NOT send its bytes to the summarizer. Compaction SHALL NOT delete image blobs. The session SHALL NOT store the estimate: the recorded usage is the provider's count for the request as built.

#### Scenario: A long session compacts once

- **GIVEN** a recorded long session that passes the threshold
- **WHEN** the next model request is composed
- **THEN** it compacts exactly once, the next request is under 60% of the selected model's window, a `compaction` entry records the summary and replaced ids, `CompactionApplied` is emitted, and replay still matches

#### Scenario: Compaction defaults to the chat profile

- **GIVEN** different chat and fast profiles and no explicit compaction profile
- **WHEN** compaction runs
- **THEN** the chat profile performs the summary call

#### Scenario: Fast compaction requires opt-in

- **GIVEN** different chat and fast profiles and compaction explicitly assigned to fast
- **WHEN** compaction runs
- **THEN** the fast profile performs the summary call and its usage is attributed to `compaction`

#### Scenario: Tool pairs are never split

- **GIVEN** a tail boundary falling between a tool call and its result
- **WHEN** compaction runs
- **THEN** the boundary expands so the pair stays together in the kept tail

#### Scenario: Compactor failure leaves the request unchanged

- **GIVEN** a summarization call that fails
- **WHEN** compaction is attempted
- **THEN** the request is sent unchanged and the failure is reported

#### Scenario: Resume after compaction

- **GIVEN** a session file containing a compaction entry
- **WHEN** the session is loaded and its history reconstructed
- **THEN** the history is the summary plus the messages after the replaced entries

#### Scenario: Images count toward the trigger

- **GIVEN** a history with images whose placeholder text alone is small
- **WHEN** the request size is estimated
- **THEN** each image adds `max(256, width × height / 750)` tokens and compaction triggers on that estimate

#### Scenario: The summarizer never receives image bytes

- **GIVEN** a history containing an image part
- **WHEN** the summarization request is built
- **THEN** the transcript carries `[image <w>x<h>]` and no image data

#### Scenario: Admission moves the trigger later

- **GIVEN** a history whose only large item is a tool result over the spill threshold and whose unprojected size would pass 80% of the window
- **WHEN** the request is composed
- **THEN** the estimate is over the pointer text as sent, no compaction fires, and the history is unchanged

### Requirement: System prompt and project instructions

The agent SHALL compose its system prompt from an embedded `system-prompt.md` template: identity, the available tools by name, and the working rules (read before edit, verify after change). The composer SHALL append the runtime facts (OS, resolved shell, canonical working directory, UTC date) and the contents of every `AGENTS.md` found from the repository root (worktree root when there is no repository) down to the working directory, in root-to-leaf order, each block introduced by its path. It SHALL then append the project notes file, `LUNATE.md`, from the repository root (the worktree root when the repository root is not an ancestor of the worktree), under its own heading: when both files exist, the `AGENTS.md` content comes first and its rules win if a note disagrees, because notes carry facts and `AGENTS.md` carries rules. A missing notes file SHALL add no block. The notes block SHALL be bounded to the first 8,000 characters; above that it SHALL carry a marker naming the omitted character count and pointing at `LUNATE.md` for the rest. When `LUNATE_DATE` is set to an ISO `yyyy-MM-dd` date, the composer SHALL use it as the prompt's UTC date; an invalid value SHALL fail with an error naming the variable and the expected format. The composed prompt SHALL stay under 1,000 tokens (asserted with a documented heuristic), excluding user `AGENTS.md` and `LUNATE.md` content; the ceiling covers Lunate's own text, so it includes every shipped class overlay composed onto the base. The composed prompt SHALL be delivered through the harness system prompt so that it leads the model request as its system message.

The template is the base of the prompt. On top of it the composer SHALL add the shipped **class
overlay** for the prompt class the chat profile resolves to, as its own section after the base and
after the `AGENTS.md` chain and the project notes the base substitutes, joined with one blank line.
A class whose overlay is not shipped SHALL add no section, so a class without an overlay composes the
base alone. The class overlay SHALL compose on every composition path — print, interactive and ACP —
and before any mode overlay a later layer ships; a mode overlay, where one is shipped, SHALL compose
after the class overlay and only in its own mode. Class overlays SHALL be embedded resources and
SHALL never be read from a file, a setting or a remote source at composition time. The composition
SHALL be deterministic: the same workspace, tool names, prompt class and date compose the same bytes.
The launch directives SHALL be applied after every layer: `--system-prompt` still replaces the whole
composed prompt, including the class overlay, and `--append-system-prompt` still appends one section
after it.

#### Scenario: Composed prompt leads the request

- **GIVEN** a harness configured with the composed prompt and a fake model client
- **WHEN** a run starts
- **THEN** the request's first message is the composed system prompt

#### Scenario: AGENTS.md chain is appended root to leaf

- **GIVEN** a repository with `AGENTS.md` at the root and in a nested directory, running in that directory
- **WHEN** the prompt is composed
- **THEN** both files appear, root first, each under its relative path

#### Scenario: Project notes follow the rules

- **GIVEN** a repository whose root carries `AGENTS.md` and `LUNATE.md`
- **WHEN** the prompt is composed from a nested working directory
- **THEN** the `AGENTS.md` blocks appear first and the notes block appears after them, headed as the project notes file from the repository root

#### Scenario: Missing notes file adds nothing

- **GIVEN** a repository with an `AGENTS.md` and no `LUNATE.md`
- **WHEN** the prompt is composed
- **THEN** no notes block or notes heading appears

#### Scenario: The notes read budget is explicit

- **GIVEN** a `LUNATE.md` longer than 8,000 characters
- **WHEN** the prompt is composed
- **THEN** the notes block carries the first 8,000 characters and a marker stating how many characters were omitted and naming `LUNATE.md` for the rest

#### Scenario: Budget holds with an empty chain

- **GIVEN** no `AGENTS.md` and no `LUNATE.md` files and every shipped prompt class in turn
- **WHEN** the prompt is composed
- **THEN** each composed prompt measures under 1,000 tokens by the documented estimator

#### Scenario: Pinned date for deterministic sessions

- **GIVEN** `LUNATE_DATE=2026-10-18`
- **WHEN** the prompt is composed
- **THEN** the prompt carries `2026-10-18` as its UTC date

#### Scenario: Invalid date pin fails actionably

- **GIVEN** `LUNATE_DATE` set to a non-date value
- **WHEN** the prompt is composed
- **THEN** composition fails with an error naming `LUNATE_DATE` and the expected format

#### Scenario: The class overlay follows the base

- **GIVEN** a profile whose prompt class ships an overlay
- **WHEN** the prompt is composed for it
- **THEN** the base template's text comes first and the overlay's text follows it as one section

#### Scenario: The class overlay composes on every path

- **GIVEN** a print run, an interactive session and an ACP session whose selected profile names `small`
- **WHEN** each composes its prompt
- **THEN** each one's composition is the base followed by the small class overlay, and none carries a
  mode overlay

#### Scenario: A class without an overlay composes the base alone

- **GIVEN** a profile whose prompt class ships no overlay
- **WHEN** the prompt is composed for it
- **THEN** the composed prompt is exactly the base prompt for that workspace

#### Scenario: A replaced prompt drops the class overlay

- **GIVEN** a launch that replaces the system prompt and a profile whose class ships an overlay
- **WHEN** the prompt is composed
- **THEN** the composition is the replacement text plus any appended directive, with no base and no overlay

### Requirement: Small prompt class overlay

The shipped `small` class overlay SHALL carry two instructions in this order: locate first — find
the file that owns an answer in the repository's prose before answering; then verify before
finishing — before reporting a task done, re-read the changed file or run the narrow check that
demonstrates the change and say which evidence was used, and when no check is available say what
was not verified instead of asserting success. A profile whose prompt class is `standard` SHALL
compose neither instruction. The overlay SHALL be an embedded resource of the binary, so a build
cannot drop its text silently, and the composed `small` prompt SHALL stay within the 1,000-token
budget measured by the documented `chars / 4` estimator.

#### Scenario: Small prompt carries locate-first then verify-before-finishing

- **GIVEN** a profile selecting the `small` prompt class
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt contains the locate-first text before the verify-before-finishing
  text in that order

#### Scenario: Standard prompt carries neither instruction

- **GIVEN** a profile selecting the `standard` prompt class
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt contains neither the locate-first nor the verify-before-finishing
  text

#### Scenario: The small overlay ships in the embedded resources

- **GIVEN** the built Lunate.Coding assembly
- **WHEN** its embedded resources are read for the `small` class overlay
- **THEN** the resource exists and its text carries both the locate-first and verify-before-finishing
  instructions

#### Scenario: The composed small prompt stays within the token budget

- **GIVEN** an empty `AGENTS.md` chain and a profile selecting `small`
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt measures under 1,000 tokens by the documented `chars / 4` estimator

### Requirement: Steering injection

The harness SHALL accept steering messages through a queue on its options while a run is active. The loop SHALL drain the queue before each model request, only after every tool result of the batch has been appended — never between a tool call and its result. Each drained message SHALL be appended to the history and, when a session is attached, to the session, then announced by a `SteeringInjected` event carrying the run id and the entry id (null without a session). Only the top-level run drains steering; leftover messages stay queued and the frontend may reclaim them.

#### Scenario: Steering lands after the batch, never inside it

- **GIVEN** a step with multiple tool calls and a queued steering message
- **WHEN** the loop processes the batch
- **THEN** every call/result pair is appended adjacently, and the steering message is appended after the batch's last result and before the next assistant message

#### Scenario: Leftover steering stays queued

- **GIVEN** a queued steering message that no model request follows
- **WHEN** the run ends
- **THEN** the message remains in the queue, reclaimable by the frontend, and no run starts automatically

#### Scenario: Nested calls never steer

- **GIVEN** a queued steering message and a nested tool call
- **WHEN** the nested call runs
- **THEN** the queue is not drained by it

### Requirement: Subagent runs

`AgentHarness` SHALL stamp a per-run subagent seam into every `ToolContext` it builds: `ToolContext.Subagents`, an `ISubagentRunner` whose `RunAsync(SubagentRequest request, CancellationToken ct)` starts a child run on the request's prompt and returns a `SubagentResult` (child session id when the parent has a session, child run id, output text, stop reason, error flag, tokens used); `Depth` SHALL report the run's spawn depth (0 for a top-level run). The request MAY carry `MaxSteps` and `AllowedTools`, a tool allow-list naming a subset of the run's own offered tools — the child's registry SHALL be exactly that subset (parent order; an unknown name refuses the spawn with a teaching error naming it; null means the parent's full set) — and `WorkspaceRoot`, the child run's worktree root: it SHALL be canonicalized and SHALL be a worktree of the same repository as the parent (the same git-common-dir); null SHALL inherit the parent's workspace, naming the parent's own root SHALL behave as the inherit case, a missing path or non-directory SHALL refuse the spawn with a teaching error naming the path, and a root outside the repository SHALL refuse with its own teaching error. Per-spawn values SHALL only tighten the resolved limits (values above the ceiling are clamped, never loosened). The child run SHALL execute on a child `AgentHarness` composed from the parent's live facts — the model client selected by the configured `subagents` usage default (or the parent's selected model when no subagent profile is configured), hooks, mutation queue, file-change sink and approver — with the working directory and the offered tool set following the request's workspace: without a workspace root (or with the parent's own) the child inherits the parent's working directory and the parent's offered tools as allowed; with another root the child runs in that root and its offered tools SHALL be built for it by the composer's workspace-tool factory — absent that factory the spawn SHALL refuse with a teaching error, never run with the parent's tools in the wrong directory — and an allow-list SHALL name a subset of that built set by the same subset rules. Project MCP tools SHALL NOT be offered to a child running in another root unless their server is explicitly marked workspace-independent (their servers run in the parent's directory); the child SHALL use the parent session's loaded extensions as-is — no per-worktree rediscovery and no trust prompts mid-run. The child runs with the parent's system prompt, the request's prompt as user input and its own run id. The child's events SHALL be forwarded onto the parent's event stream with `ParentRunId` set to the parent run id, their own run id and session id intact, and call ids not rewritten; consumers of a stream SHALL scope events by run id, and hook payloads fired during a child run SHALL carry the child's run id and the parent run id. When the parent has a session, a child session file SHALL be created beside the parent's and `AppendChildSession(childSessionId, runId)` SHALL be appended before the child run starts; without a parent session the child still runs and the child session id is null. The child run's cancellation token SHALL be linked to the caller's token — cancelling the call or the parent run cancels the child (it stops `cancelled`) — and `RunAsync` SHALL join the child before returning. The child's tool approvals SHALL go through the parent's approver, which SHALL identify the asking run (run id, parent run id, depth, and the asking run's workspace root so a prompt can show where the call will act), never bypass it, and a session-wide "always" grant SHALL apply across the whole run tree. Core SHALL enforce, as teaching error results naming the limit (and its setting key where the limit is a setting), never exceptions: depth — fixed at 1 in this version (a child run's runner refuses every spawn, `depth_limit`; configurable depth arrives later behind a hard ceiling); concurrency — `subagents.concurrency` (default 4), tree-wide across every live child run of one top-level run, refused immediately while the limit is held (`concurrency_limit`); token budget — `subagents.tokenBudget` (default 100 000 cumulative input+output tokens per child run) and `subagents.treeTokenBudget` (default 500 000 per top-level run tree), checked before each model call (the tighter remaining budget applies; the child stops with `token_limit` and returns its partial result; a spawn with no tree budget left is refused). Limits SHALL resolve from settings (the `subagents` section; `unlimited` only as the explicit literal value) and lower-trust sources — per-spawn requests, and project-scoped overrides when a project settings layer exists — SHALL only tighten them. `SubagentResult.StopReason` SHALL use the run vocabulary (`stop`, `cancelled`, `step_limit`, `length`, `token_limit`) plus the runner refusals (`depth_limit`, `concurrency_limit`, `token_limit`, `workspace_missing`, `workspace_outside_repository`, `workspace_tools_unavailable`) and `error` for a child run that ended in a run error; `IsError` SHALL be true for everything except `stop` and `length`. The child's usage SHALL roll up to the parent run's accounting, and the child session file SHALL keep the child's own usage lines.

#### Scenario: A child run is linked and visible on the parent stream

- **GIVEN** a top-level run with a session and a tool call that runs a subagent
- **WHEN** the child run executes and finishes
- **THEN** the child's events appear on the parent's stream with `ParentRunId` set to the parent run id and their own run id and session id, hook payloads carry both run ids, and the parent session contains a child-session link whose ids equal the child's run id and session id

#### Scenario: The allow-list can only narrow

- **GIVEN** a spawn request naming a subset of the run's tools
- **WHEN** the child runs
- **THEN** only the named tools are offered to the child's model, an unknown name refuses the spawn with a teaching error, and a null list offers the parent's full set

#### Scenario: Approvals route through the parent approver with the asking run named

- **GIVEN** a parent run whose approver records the asking run and denies the child's tool call
- **WHEN** the child requests that tool
- **THEN** the decision comes from the parent's approver (the recording approver saw the request with the child's run id, parent run id and depth) and the child receives the refusal as an error result

#### Scenario: An "always" grant covers the run tree

- **GIVEN** a session-wide "always" granted while a child run asked for a tool
- **WHEN** the parent or a sibling run uses that tool afterwards
- **THEN** no prompt is raised again for it anywhere in the tree

#### Scenario: Cancellation propagates and the runner joins

- **GIVEN** a child run in progress
- **WHEN** the caller's token is cancelled
- **THEN** the child stops with `cancelled`, no further child events are forwarded, and `RunAsync` returns without hanging

#### Scenario: Depth, concurrency and token limits are enforced as results

- **GIVEN** a child run at depth 1, a tree holding `subagents.concurrency` children, and a child whose usage reaches `subagents.tokenBudget` (or the tree's remaining budget)
- **WHEN** further subagent calls execute or the over-budget child reaches its next model call
- **THEN** each spawn refusal is an error result naming its limit and setting key (`depth_limit` / `concurrency_limit` / `token_limit`), the over-budget child stops with `token_limit` returning its partial result, and the session never crashes

#### Scenario: Call ids are scoped by run id, not rewritten

- **GIVEN** a parent and a child whose tool calls both use the call id `call_1`
- **WHEN** their events interleave on the parent stream
- **THEN** every event carries its run id, forwarded child events carry `ParentRunId`, and consumers that key by `(RunId, CallId)` never mix the two calls

#### Scenario: A workspace child runs in its own root

- **GIVEN** a spawn request naming a workspace root other than the parent's and a composer-provided workspace-tool factory
- **WHEN** the child runs and edits a file
- **THEN** the child's working directory and offered tools are built for that root (its write lands there, not in the parent's), and the child session header records that root's repository identity and worktree path

#### Scenario: A workspace request without a tool factory refuses

- **GIVEN** a spawn request naming another workspace root and no composer-provided workspace-tool factory
- **WHEN** the spawn executes
- **THEN** it returns a `workspace_tools_unavailable` teaching error and no child run starts; a missing or non-directory root returns a `workspace_missing` teaching error naming the path, and a root that is not a worktree of the parent's repository returns a `workspace_outside_repository` teaching error

#### Scenario: A workspace child's ask is labelled with its root

- **GIVEN** a child running in another worktree whose tool call needs approval
- **WHEN** the parent's approver receives the ask
- **THEN** the request carries the child's run id, parent run id, depth and workspace root, and the prompt shows where the call will act

#### Scenario: A child uses the configured subagent profile

- **GIVEN** a parent chat profile and a different configured `subagents` profile
- **WHEN** the parent starts a child run
- **THEN** the child model call uses the `subagents` profile and its usage is attributed to `subagents`

#### Scenario: An unset subagent profile defaults to chat

- **GIVEN** a chat profile and no explicit `subagents` profile
- **WHEN** a child run starts
- **THEN** the child uses the chat profile and its usage is still attributed to `subagents`

### Requirement: Compaction focus instructions

`/compact` SHALL accept optional trailing text and pass it to the summarization call as focus instructions: the fixed summarization sections (goal, decisions, files touched, open problems) SHALL remain and the focus text SHALL be appended as a separate labelled block. The focus SHALL apply to that compaction only — it SHALL NOT be stored in the session, recorded on the `compaction` entry, or used by any later compaction, including an automatic one. An empty or whitespace-only argument SHALL behave exactly as `/compact` today. An argument longer than 1,000 characters SHALL be refused with a notice naming the limit, and nothing SHALL be compacted.

#### Scenario: Focus reaches the summarizer beside the fixed sections

- **GIVEN** a session with compactable history
- **WHEN** the user runs `/compact focus on the flaky test`
- **THEN** the summarization request contains the focus text and the goal, decisions, files and open-problems sections, and the resulting summary is recorded normally

#### Scenario: Focus does not outlive its call

- **GIVEN** a manual compaction that used focus instructions
- **WHEN** a later automatic compaction runs in the same session
- **THEN** its request contains none of the earlier focus text

#### Scenario: Focus is not persisted

- **GIVEN** a compaction that used focus instructions
- **WHEN** the session file is read
- **THEN** the `compaction` entry holds `summary` and `replaces` only and the focus text appears nowhere in the file

#### Scenario: An over-long argument is refused

- **GIVEN** an argument of 1,001 characters
- **WHEN** `/compact` is submitted
- **THEN** a notice names the 1,000-character limit, no summarization call is made, and the history is unchanged

#### Scenario: An empty argument is the old behaviour

- **GIVEN** compactable history
- **WHEN** `/compact` is submitted with no argument or only spaces
- **THEN** the fixed prompt is used and the summary is recorded as before

### Requirement: Approval seam escalates through the decision layer

The agent loop SHALL consult the decision layer only at the approval seam, between a proposed tool
call and its execution, and SHALL apply the tighten-only invariant there rather than in any consumer
or tool. When the decision recommends `deny` for a call the allow envelope would permit, the loop
SHALL call a prompt-capable approver with escalation details, forcing the ordinary prompt even if
the approver ignores the escalation flag. The prompt SHALL show the recommendation, probability and
model id. When no user is present, including print mode, unattended queue runs, ACP without a client
prompt and `--yolo`, the loop SHALL deny the call, fail-closed, with a notice. With the opt-in gate,
`--yolo` SHALL auto-approve other calls and deny escalated calls; plain `--yolo` SHALL be unchanged.
An `approve` recommendation SHALL NOT change the outcome. Failed or unavailable decisions SHALL
leave the ordinary approval flow unchanged. Decision events emitted while the loop resolves an ask
SHALL belong to the asking run's event stream.

#### Scenario: An ask resolves through the single seam

- **GIVEN** a tool call that requires an approval ask while decision consumption is active
- **WHEN** the loop resolves the ask
- **THEN** the decision is proposed, validated and recorded during the ask, and the tightened outcome
  is applied at the seam before any tool runs

#### Scenario: Escalation becomes a user ask

- **GIVEN** a decision that recommends `deny` for an allowed call while a user is present
- **WHEN** the loop applies the decision
- **THEN** the user is asked, and no other tool call in the run is affected

### Requirement: The decide tool is an information-only caller

The loop SHALL offer a `decide` tool to the chat model only when a `decision` usage profile is
configured. The tool SHALL hand the primitive a state and one or more named questions in a single call
and return the per-question results. Its result SHALL be information: it SHALL NOT grant or skip an
approval, SHALL NOT answer a question the user was asked, and SHALL NOT alter the approval seam.

#### Scenario: The tool result changes no approval

- **GIVEN** a model that calls `decide` and then calls a tool the decision described
- **WHEN** the loop resolves that call
- **THEN** the approval path behaves exactly as it would have without the decision

### Requirement: Context admission

Every tool result SHALL pass one admission path before it enters the history: mask (when a mask is configured), project a tool-authored `FullOutput`, spill over the threshold, and bound the in-band text to a preview and pointer. The `ToolCallResult` event, the history message and the session entry SHALL carry the same admitted text; the spill file SHALL carry the masked full text. Masking SHALL run before spilling, so no raw value is written to disk or emitted. The loop SHALL NOT rewrite a tool's answer beyond masking and the bound, and SHALL NOT reorder, summarise or drop a result on its own judgement. A superseded read result SHALL be replaced in the in-memory history, so the next request and the compaction estimate both see the one-line notice while the session entry keeps the original text.

#### Scenario: One text reaches every consumer

- **GIVEN** a tool result over the threshold with a configured mask
- **WHEN** the result is admitted
- **THEN** the event, the request and the session entry are identical, the spill file holds the masked full text, and the pre-mask text is in none of them

#### Scenario: Admission is not a summarizer

- **GIVEN** a tool whose `Output` is three lines and whose `FullOutput` is a transcript
- **WHEN** the result is admitted
- **THEN** the request contains exactly those three lines and the pointer

#### Scenario: Stale read results are replaced in the history

- **GIVEN** a history containing a read result that a later mutation superseded
- **WHEN** the next request is built
- **THEN** the request carries the one-line stale notice instead of the read text, while the session entry is unchanged and a resumed load still sees the original

### Requirement: Cost and wall-clock run limits

The loop SHALL enforce an optional cost limit and an optional wall-clock limit beside `MaxSteps`.
Both SHALL be off when unset.

The cost limit SHALL be a positive US-dollar amount. The loop SHALL price every usage record it
accounts — the run's own model calls, routed calls, decision calls and nested calls — from the
catalog when the provider does not report an amount, and from the provider-reported amount when it
does. The record's model id SHALL be resolved in the scope of the provider the run selected before
it is priced, so the id a provider echoes on the wire prices as the selected preset instead of
falling to an unpriced bare-id lookup; an id that names no entry, or whose bare wire id several
presets serve outside that scope, remains unpriced rather than guessed. A usage record that cannot
be fully priced SHALL NOT be counted as zero: the record is unpriced. With a cost limit configured
and unpriced accounting present, the run SHALL refuse to start unless the host set
`AllowUnpricedCost`; with that option, unpriced records contribute nothing and the limit applies to
the priced spend only.

The limit SHALL be checked after every accounted usage and before every model request. The run
SHALL end when the cumulative spend is greater than or equal to the limit; the exact boundary
triggers. A limit end SHALL emit the matching limit event and then `RunFinished(cost_limit)`, with
no further model or tool call. The event SHALL carry the limit and the spend reached.

The wall-clock limit SHALL use one monotonic timer per run, started when the run starts. The run
SHALL end when the elapsed run time is greater than or equal to the limit, including while a model
call is in flight; the exact boundary triggers. It SHALL emit `TimeLimitReached` and then
`RunFinished(time_limit)` with no further work. The event SHALL carry the limit and the elapsed time
reached.

When a session is attached, the limit end SHALL be recorded in that session in a form a resume can
read back. A resumed run SHALL seed its spend from the session's recorded usages, so the cost limit
applies to the session's cumulative spend rather than resetting at restart. The seed SHALL use the
same provider-scoped resolution, so a session whose entries name the provider's wire id keeps its
spend across the resume.

#### Scenario: The cost limit triggers exactly at the boundary

- **GIVEN** a harness with a priced model and a cost limit equal to the cost of one recorded usage
- **WHEN** the run accounts exactly that usage
- **THEN** `CostLimitReached` carries the limit and the same spend, `RunFinished(cost_limit)` ends the run, and no further model or tool call happens

#### Scenario: Spend below the boundary does not trigger

- **GIVEN** a harness whose usage costs less than the configured cost limit
- **WHEN** the run finishes normally
- **THEN** no cost limit event is emitted and the stop reason is `stop`

#### Scenario: The wall-clock limit triggers exactly at the boundary

- **GIVEN** a harness with a wall-clock limit and a run whose elapsed time reaches exactly the limit
- **WHEN** the loop next checks the run
- **THEN** `TimeLimitReached` carries the limit and that elapsed time, and `RunFinished(time_limit)` ends the run

#### Scenario: A model call in flight is stopped by the timer

- **GIVEN** a wall-clock limit that expires while a model call is streaming
- **WHEN** the timer fires
- **THEN** the run emits `TimeLimitReached` and `RunFinished(time_limit)` and does not hang

#### Scenario: Unpriced accounting refuses a cost limit

- **GIVEN** a cost limit on a model with no known price and `AllowUnpricedCost` off
- **WHEN** the harness is built
- **THEN** it refuses with a message naming the model and the unpriced option

#### Scenario: The limit is recorded in the session

- **GIVEN** a sessioned run that reaches either limit
- **WHEN** the session file is read
- **THEN** an extension entry names the limit, its value and the spend or elapsed time reached

#### Scenario: A resumed session keeps its spend

- **GIVEN** a session recording a priced usage and a resumed harness whose cost limit equals that spent amount
- **WHEN** the resumed run starts
- **THEN** it ends with `cost_limit` before any model request, and the event's spend equals the recorded spend

#### Scenario: A wire-id usage counts towards the limit

- **GIVEN** a harness on a catalog model whose wire id differs from its catalog id, a provider that echoes that wire id with its usage, and a cost limit equal to the record's catalog cost
- **WHEN** the run accounts the usage
- **THEN** `CostLimitReached` carries that spend, so the limit counts what the JSON stream prices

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

### Requirement: Image parts in model requests with usages.vision

The harness SHALL store every image attachment through the session's image store and SHALL append a session message whose image parts are `ImageContentReference` values (digest, mime, width, height), never image bytes. Before each model request it SHALL hydrate those references into Microsoft.Extensions.AI `DataContent` parts for the provider, reading the blob from the session store or the in-memory store of a no-session run, when the active chat model declares image input. A tool result carrying `Images` SHALL append its tool-role message with the placeholder text and then one user-role message carrying the image contents with the text `Image from <tool>: [image <w>x<h>].`; the follow-up user message is the portable carrier because the OpenAI chat-completions adapter maps image content only in user-role messages, not in tool-role results. A resumed session SHALL hydrate the same way.

When the chat model's known capabilities say it accepts no images, the harness SHALL instead describe each referenced image through the `vision` usage's profile when that profile's model declares image input, and the request copy SHALL replace the reference with text carrying the description and the image's exact `[image <w>x<h>]` placeholder. It SHALL call the vision profile once per distinct image digest per harness and reuse the description on later requests, emitting one `ImageDescribed` event per description with the profile and model that produced it. A vision-profile failure SHALL fail the run before the chat request, naming both the chat model's image refusal and the vision profile's error. With no vision-capable `vision` profile the harness SHALL fail the run before the request, naming the chat model id and the number of images in the request, and SHALL NOT drop them. A missing referenced blob SHALL fail the run before the first request, naming the digest and the path; the request SHALL NOT silently drop the image.

#### Scenario: A read image becomes a tool message and a user image message

- **GIVEN** a `read` call returning `[image 1024x768]` and PNG bytes
- **WHEN** the loop appends the result
- **THEN** the session gains the tool message with the placeholder and one user message whose contents carry the image reference, and the next request carries `DataContent`

#### Scenario: Resume rehydrates the image

- **GIVEN** a schema 3 session referencing a stored blob
- **WHEN** the session is resumed and a request is built on a vision model
- **THEN** the request carries the image bytes as `DataContent` and the session file still carries only the reference

#### Scenario: Resume on a text-only model fails

- **GIVEN** a schema 3 session referencing a stored blob, a model without image input, and no vision-capable `vision` profile
- **WHEN** the session is resumed and a request is built
- **THEN** the run fails naming the model id and the image count before any request, and no request carries the image

#### Scenario: Resume on a text-only model with a vision profile replaces the image

- **GIVEN** a schema 3 session referencing a stored blob, a model without image input, and a `vision` profile that declares image input
- **WHEN** the session is resumed and a request is built
- **THEN** the vision profile receives the bytes and the chat request carries its description and the placeholder, not the image

#### Scenario: A missing blob stops the run

- **GIVEN** a session referencing a digest whose blob is missing
- **WHEN** the harness is built for the run
- **THEN** it fails naming the digest and expected path before any request

#### Scenario: A no-session run keeps images in memory

- **GIVEN** a `--no-session` run with an attached image
- **WHEN** the request is built on a vision model
- **THEN** the image reaches the provider from memory and no file is written

#### Scenario: A vision-profile failure stops before the chat request

- **GIVEN** a text-only chat model, a `vision` profile, and a vision request that fails
- **WHEN** the request is built
- **THEN** the run fails naming both errors and the chat model receives no request

### Requirement: Mode overlays

On top of the base prompt and the class overlay the selected profile's class composes, the composer
SHALL append at most one **mode overlay**, and only for a print (`-p`) run whose `printOverlay`
settings row is on (the row is `agent-config`'s, and it is user-settings only — a project settings
file cannot select the layer, so a cloned repository cannot change the prompt the run composes): the
embedded `print` overlay section then composes after the base and the class overlay, with the
`AGENTS.md` chain and the notes already substituted, as ADR-0048's fixed order puts the mode layer
last. The layer SHALL merge disabled: with the row unset a print run SHALL compose no mode overlay —
the bytes the composition carried before the layer existed, plus the class overlay when the selected
profile's class ships one, byte for byte — and an interactive run and an ACP run SHALL compose no
mode overlay whether or not the row is on, because the section exists only for the mode with nobody
in it; a class overlay is not a mode overlay and composes on every path, as `System prompt and
project instructions` says. The overlay SHALL be an embedded resource of the binary, so a release
changes it and nothing is fetched at runtime. The section SHALL state that the run is unattended, the
workflow the model follows there — reproduce the problem first, fix it, verify it with the test that
reproduced it, and stop when it is verified — and where the run stops. The 1,000-token budget SHALL
cover Lunate's own text — the base plus every layer composed onto it — and not the `AGENTS.md` chain
or the project notes. The launch directives SHALL keep their rule over the composed prompt: a
replacement `--system-prompt` is the whole prompt and replaces the overlay with it, and an
`--append-system-prompt` still appends last. A layer SHALL change only text, the mode's model-facing
tool set and limits — the tool set may be narrowed and never widened (which tools a print run
withholds is `print-mode`'s) — and SHALL NOT change the approval tier, the tool contract, the
provider, the session format or the usage accounting (ADR-0048 decision 2).

#### Scenario: The print overlay is off by default

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the prompt is composed
- **THEN** it is the composition with no mode overlay section — the base prompt, plus the class
  overlay when the selected profile's class ships one — byte for byte

#### Scenario: The print overlay composes last

- **GIVEN** a print run with `printOverlay` on in a repository whose `AGENTS.md` carries a rule
- **WHEN** the prompt is composed
- **THEN** the prompt is the base with the `AGENTS.md` block substituted, followed by the `print`
  overlay section, which states that the run is unattended, the four workflow steps and where the
  model stops

#### Scenario: The mode layer follows the class layer

- **GIVEN** a print run with `printOverlay` on and a profile naming `small`
- **WHEN** the prompt is composed
- **THEN** the prompt is the base prompt, then the small class overlay, then the `print` overlay
  section, in that order

#### Scenario: A project settings row cannot turn the mode layer on

- **GIVEN** a print run whose user settings file carries no `printOverlay` row and whose project
  settings file sets it to `true`
- **WHEN** the prompt is composed
- **THEN** it is the base composition with no mode overlay section, byte for byte, and the run
  reported the ignored project row as a warning

#### Scenario: Interactive and ACP compose the base unchanged

- **GIVEN** an interactive run and an ACP run with the same workspace, tool names, shell and date,
  with the `printOverlay` row on or off
- **WHEN** each composes its prompt
- **THEN** both carry no mode overlay section: each is the base composition, plus the class overlay
  when its selected profile's class ships one, and that text is unchanged from before this rule

#### Scenario: The budget covers every layer

- **GIVEN** an empty `AGENTS.md` chain and a print run with `printOverlay` on
- **WHEN** the prompt is composed
- **THEN** the base plus the `print` overlay measures under 1,000 tokens by the documented estimator

#### Scenario: A replacement directive replaces the overlay too

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the prompt is composed
- **THEN** the composed prompt is exactly `<text>` and carries no mode overlay section

### Requirement: Turn meter in the model request

When the model-context meter is enabled, the harness SHALL compose a turn meter before every model
call of a run and append it to that model request as context: the steps used (the run's completed
model calls), the steps remaining (the resolved step ceiling minus the steps used), the run's spend
in US dollars and the run's elapsed time. The meter SHALL be rendered from the configured text
template with those values, formatted with `CultureInfo.InvariantCulture`, so its bytes do not
depend on the machine culture. The rendered meter SHALL be one user-role context message appended
after the history: it SHALL NOT be appended to the history, mirrored into the session or recorded,
and the system message and every earlier message SHALL keep their bytes between two requests of one
run, so the prompt cache prefix does not move. The spend SHALL be the current run's priced spend
over the root run and its child runs; a run with any unpriced usage SHALL render `unpriced` rather
than a zero, and a positive spend below `$0.0001` SHALL render as `<$0.0001`.

The model-context layer SHALL be off by default, so with it off the request is byte-for-byte the
unmetered one and no meter message is appended. A separate TUI layer MAY be on while the model layer
is off: the harness SHALL still render the meter and hand it to the host's observer, without
appending it to the request. The template SHALL support the placeholders `{steps}`, `{max}`,
`{remaining}`, `{spend}` and `{elapsed}`; `{elapsed}` SHALL render whole seconds below one minute
(`45s`), minutes and two-digit seconds from one minute (`2m03s`) and hours plus two-digit minutes
from one hour (`1h02m`), all culture-invariantly.

#### Scenario: Every model call carries the meter

- **GIVEN** a harness with the model-context meter enabled, a step ceiling of 50 and a fake model client that calls one tool and then answers
- **WHEN** the run executes
- **THEN** the first request's last message is the rendered meter with 0 steps used and 50 remaining, and the second request's meter carries 1 step used and 49 remaining

#### Scenario: The meter leaves the prompt prefix untouched

- **GIVEN** a run whose second model request follows a tool result
- **WHEN** the two requests are compared
- **THEN** the system message and every history message are byte-identical between them, and only the trailing meter message differs

#### Scenario: The meter is transient

- **GIVEN** a run with a session attached and the model-context meter enabled
- **WHEN** the run ends and the session is read back
- **THEN** no session message entry carries the meter text, and the history holds no meter message

#### Scenario: A disabled model layer adds nothing

- **GIVEN** a harness with the model-context meter off
- **WHEN** a run executes
- **THEN** no request carries a meter message, so the request is byte-for-byte the unmetered one

#### Scenario: A footer-only meter observes without touching the request

- **GIVEN** a harness with the model-context layer off, the TUI layer on and an observer
- **WHEN** a run executes
- **THEN** the observer receives the rendered meter and no request carries a meter message

#### Scenario: Unpriced spend never reads as zero

- **GIVEN** a run whose model has no catalog pricing
- **WHEN** the meter renders
- **THEN** `{spend}` renders `unpriced`

#### Scenario: Tiny spend keeps the footer's money format

- **GIVEN** a run whose priced usage totals less than `$0.0001`
- **WHEN** the meter renders
- **THEN** `{spend}` renders `<$0.0001`

#### Scenario: The model's subagent usage counts in the spend

- **GIVEN** a run whose child (subagent) run reports priced usage and whose own call reports priced usage
- **WHEN** the meter renders
- **THEN** the spend is the sum of both records

#### Scenario: The meter renders culture-invariantly

- **GIVEN** a meter state with 3 steps used, 50 steps, `$1.25` spend and an elapsed time of 62 seconds
- **WHEN** the meter renders under a comma-decimal culture and under the invariant culture
- **THEN** both render `[meter] steps 3/50 · 47 left · $1.25 · 1m02s`

#### Scenario: Elapsed renders in seconds, minutes and hours

- **GIVEN** elapsed times of 45 seconds, 123 seconds and 3,720 seconds
- **WHEN** `{elapsed}` renders
- **THEN** it reads `45s`, `2m03s` and `1h02m`

### Requirement: The harness tool-calling outcome is a closed set

`AgentToolCallingResult` SHALL be a C# 15 closed hierarchy. The harness's dispatch SHALL name every
outcome and SHALL NOT contain a wildcard arm that lets the call proceed. A call SHALL reach the
approval prompt only through an explicit `Proceed` outcome; an outcome the harness does not name
SHALL fail the build instead of falling through to running the call.

#### Scenario: Every outcome is handled by name

- **GIVEN** the `Proceed` and `Block` outcomes
- **WHEN** the harness maps a tool-calling result
- **THEN** each outcome has its own arm and no wildcard proceeds with the call

#### Scenario: A blocked call never reaches approval

- **GIVEN** a ToolCalling handler that blocks the call
- **WHEN** the harness maps the result
- **THEN** the call is denied with the reason and nothing is approved or executed

### Requirement: Shared context-window resolution

The harness SHALL resolve the run's model context window in one place, preferring the active
model's declared positive context window and otherwise the configured catalog entry for the run's
model id; a missing, unmapped or non-positive window SHALL be treated as unknown. Compaction,
tool-output spill sizing and the file-read window SHALL all use that one resolved window. When the
window is unknown, compaction SHALL keep its documented 128,000-token default and the spill
threshold and read window SHALL fall back to their 2,000 floor rather than a larger default.

#### Scenario: One window feeds compaction and both derived sizes

- **GIVEN** a run with a catalog entry declaring a 128,000-token window
- **WHEN** the run resolves its sizes and evaluates compaction
- **THEN** compaction uses the 128,000 window and the spill threshold and read window derive from
  the same value

#### Scenario: An unknown window keeps each consumer's honest fallback

- **GIVEN** a run whose model id is unmapped or has no context window
- **WHEN** compaction and the two sizes resolve
- **THEN** compaction uses its 128,000-token default while the spill threshold and read window stay
  at 2,000
