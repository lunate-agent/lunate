# agent-tools Specification

## Purpose
The tool surface of the agent: what a tool is (our own contract with risk levels, working directory and events), how it is declared to the model without Microsoft.Extensions.AI ever invoking it, how tools are registered and found by name, and how tool output is bounded before it enters the conversation.

## Requirements

### Requirement: Tool contract

`Lunate.Agent` SHALL define tools as its own type: `ITool` with a name, a description, a hand-written JSON `ParametersSchema`, a `ToolRisk` (`ReadOnly`, `Write`, `Execute`) and `ExecuteAsync(JsonElement args, ToolContext ctx, CancellationToken ct)`; results as `ToolResult` (output, error flag, UI-only `Details`); and `ToolContext` carrying the working directory, an event sink that accepts only extension events, and the per-run subagent seam (`Subagents`, see the agent-loop specification — it starts child runs with an optional allow-list of the run's own tools and only-tightening limits) stamped by the harness alongside the run id and file-change sink. Schemas SHALL be authored by hand, never built by reflection. Error results SHALL reach the model through their instructing output text; a provider-level error flag is not sent (revisit when real tools and a live fixture exist). `ToolContext` SHALL also carry the active `ModelInfo` when the run has one, so a tool can decide whether the model supports a capability; it SHALL be null outside a run. `ToolResult` SHALL optionally carry `Images`, a list of `ImageAttachment` values (media type, width, height and bytes); `Output` SHALL remain the only in-band model-facing text and SHALL contain the `[image <w>x<h>]` placeholder for an image result, never image bytes. `ToolResult` SHALL optionally carry `FullOutput`, the complete text behind a concise `Output`; `Output` SHALL remain the result's only in-band model-facing text, and the loop SHALL spill `FullOutput` and name it in the pointer rather than send its body. The loop SHALL give the core file tools a view of the run's read ledger through `ToolContext`, null outside a run; it is how a file-reading tool records the version it served and how a file-mutating tool asks whether that version is still current.

#### Scenario: Contract is implementable without reflection

- **GIVEN** a tool implemented in a test with a hand-written schema
- **WHEN** it is exercised through the contract types
- **THEN** no reflection is involved and the result carries output, error flag and optional UI-only details

#### Scenario: Details never travel to the model

- **GIVEN** a tool result with `Details` set
- **WHEN** the loop appends the tool result to the conversation
- **THEN** only the output reaches the model — instructing text for error results — while details stay UI-only and the error flag feeds events and telemetry

#### Scenario: The subagent seam is stamped per run

- **GIVEN** a tool executed by the loop
- **WHEN** it reads its context
- **THEN** `Subagents` exposes the run's runner (its `Depth` being the run's spawn depth, shared by the run's parallel calls), and a tool executed outside the loop sees `Subagents` as null

#### Scenario: The active model is visible to a tool

- **GIVEN** a run on a catalog model with vision
- **WHEN** a tool reads its context
- **THEN** `Model` names that model and reports `SupportsVision` as true; outside a run it is null

#### Scenario: An image result carries bytes beside the placeholder

- **GIVEN** a tool returning an image attachment
- **WHEN** its result is inspected
- **THEN** `Output` is `[image <w>x<h>]`, `Images` holds the bytes and media type, and `Details` is unchanged

#### Scenario: The read ledger is stamped only inside a run

- **GIVEN** a tool executed by the loop and the same tool executed directly with a hand-built context
- **WHEN** each reads the ledger view from its context
- **THEN** the loop-run context carries the run's ledger and the hand-built context carries null

### Requirement: Declaration-only model adapter
A `ToolDeclaration` SHALL present an `ITool` to Microsoft.Extensions.AI as an `AIFunction` whose name, description and JSON schema are exactly the tool's own, and SHALL refuse execution through Microsoft.Extensions.AI on every invocation path, naming ADR-0003.

#### Scenario: Schema reaches the model unchanged
- **GIVEN** a tool with a schema authored in a particular key order and formatting
- **WHEN** the declaration exposes it
- **THEN** the schema is byte-identical to the authored raw JSON text

#### Scenario: Invocation through Microsoft.Extensions.AI is refused
- **GIVEN** a declaration adapter
- **WHEN** any Microsoft.Extensions.AI invocation path is called
- **THEN** it throws `NotSupportedException` naming ADR-0003

### Requirement: Tool registry
A `ToolRegistry` SHALL hold tools by name in registration order, SHALL reject duplicate names at registration, SHALL return null for unknown names, and SHALL expose the declaration adapters for building `ChatOptions`.

#### Scenario: Registration and lookup
- **GIVEN** two registered tools
- **WHEN** they are looked up by name
- **THEN** each returns its tool, an unknown name returns null, and the declaration list matches registration order

#### Scenario: Duplicate names are rejected
- **GIVEN** a registry that already contains a tool named `read`
- **WHEN** another tool named `read` is added
- **THEN** the registration fails immediately

### Requirement: Tool output truncation

Every tool result SHALL be admitted through one path before it enters the model's history. The spill threshold SHALL derive from the model's context window with a floor of 2,000 estimated tokens at or below a 32,768-token window, one extra estimated token per 16 tokens above that baseline, and a cap of 16,000 estimated tokens; a token is estimated as UTF-8 bytes / 4. An explicit `output.spillThresholdTokens` setting overrides the derived value in both directions, and an unknown or unmapped window uses the 2,000-token floor. A result whose model-facing text exceeds the run's resolved spill threshold or `output.toolResultLimit` characters (default 30,000) SHALL have its full model-facing text written to the session's spill file and SHALL be sent as a bounded preview plus a pointer. The preview SHALL keep at most the first 10 and last 10 lines within 2,000 characters and the pointer SHALL state the omitted character count, the estimated tokens, the line count and the absolute spill path (all counts culture-invariant) and SHALL tell the model to read the file with `offset` and `limit`. The spill file SHALL live at `<sessions-dir>/<session-id>/tool-output/<run>-<seq>.txt`, owner-only, LF, UTF-8 without BOM, with a 64 MB ceiling; `read` SHALL serve it for the owning session and for a resume of that session. For a session-owned spill file, `read` SHALL return one bounded page at a time, with the complete model-facing result at or below the run's resolved spill threshold using the spill step's UTF-8-bytes-divided-by-four estimate. Each page SHALL contain an exact contiguous text slice from the file and SHALL carry an explicit next offset or line in its result when more content remains; the model SHALL continue with another `read` call using that continuation, not a separate continuation tool or a pointer telling it to find the rest in a file. A read of a known spill file under the session's `tool-output/` directory SHALL be exempt from spill admission. The exemption SHALL match the resolved absolute path of a known spill file, not an arbitrary path prefix. No page from such a read SHALL be replaced by a spill pointer. A result at or under both limits SHALL pass through unchanged. Without a session, or when the spill write fails or the text is too large to spill, `ToolOutput.Truncate` SHALL bound the text by `output.toolResultLimit` (default 30,000 characters): output at or under the limit SHALL pass through unchanged; longer output SHALL keep the first half and last half of the budget with a marker stating the omitted character count (culture-invariant) and, when a spill file was written, its absolute path. A failed write SHALL never fail the tool: the result is still delivered and the failure is a notice. Cut points SHALL never split a UTF-16 surrogate pair; limits smaller than the marker SHALL degrade gracefully without throwing.

#### Scenario: Short output passes through

- **GIVEN** output within both limits
- **WHEN** it is admitted
- **THEN** the same string is returned unchanged

#### Scenario: Long output is cut in the middle with a marker

- **GIVEN** output longer than the limit that cannot be spilled (no session, or the write failed)
- **WHEN** it is bounded
- **THEN** the result contains the head, the marker with the omitted count and the tail, and the omitted count matches the removed characters

#### Scenario: The full output survives in a spill file

- **GIVEN** a session run and a tool result larger than the configured threshold
- **WHEN** the result is admitted
- **THEN** the full text is written to a file in the session's own directory, the pointer names that absolute path, and successive `read` calls using each returned continuation make the full content reachable

#### Scenario: A result over the token threshold spills under the character cap

- **GIVEN** a session run, a 9,000-character tool result and the default limits
- **WHEN** the result is admitted
- **THEN** the full text is in the spill file, the in-band text is a preview and pointer, and the request is under 700 estimated tokens

#### Scenario: The pointer names the file and what it omitted

- **GIVEN** a spilled result
- **WHEN** the in-band text is inspected
- **THEN** it states the omitted characters, the estimated tokens, the line count and the absolute path, and tells the model to read with offset and limit

#### Scenario: The model can read the spill file

- **GIVEN** a spill file written by the session's run
- **WHEN** the model calls `read` on the path from the marker
- **THEN** the call succeeds and returns a bounded page carrying its continuation when more content remains, and a `read` of a path outside the session's `tool-output` directory is still refused

#### Scenario: A resumed session can read it too

- **GIVEN** a session with a spilled result, loaded again
- **WHEN** its history is reconstructed and `read` opens the marker's path
- **THEN** the file still holds the full text and the read succeeds

#### Scenario: A result over the character cap also spills

- **GIVEN** a result longer than `output.toolResultLimit` but with a high token threshold
- **WHEN** it is admitted
- **THEN** it spills and the pointer says so, rather than falling back to a 30,000-character body

#### Scenario: No spill without a session

- **GIVEN** a `--no-session` run and a result over both limits
- **WHEN** the result is admitted
- **THEN** no file is written and the in-band text keeps the head/tail marker in its count-only form

#### Scenario: A failed spill never fails the tool

- **GIVEN** a session directory that cannot be written
- **WHEN** a result over the threshold is admitted
- **THEN** the tool result is still delivered with the count-only marker and the failure is reported as a notice, not a tool error

#### Scenario: Cut points never split surrogate pairs

- **GIVEN** output whose cut points fall inside an emoji
- **WHEN** it is bounded
- **THEN** the result contains no lone surrogate halves

#### Scenario: A spill read is bounded and carries its continuation
- **GIVEN** a known spill file whose content exceeds one page
- **WHEN** the model reads it
- **THEN** the result contains at most the run's resolved spill-threshold estimated-token bound and an explicit next offset or line, and does not tell the model to find the remainder in another file

#### Scenario: A spill read is exempt from spill admission
- **GIVEN** a known spill file under the session's `tool-output/` directory
- **WHEN** a page is returned by `read`
- **THEN** the page is returned directly and is not replaced by a spill pointer

#### Scenario: The model reads a spill to completion
- **GIVEN** a session-owned spill file with approximately 50,000 estimated tokens
- **WHEN** the model repeatedly calls `read` using each page's continuation until no continuation remains
- **THEN** every byte of the file is reachable, the pages join to the original text exactly, and no `read` result is a spill pointer

#### Scenario: The spill threshold scales with the context window

- **GIVEN** model catalog entries with 32,000, 128,000 and 1,000,000 token context windows
- **WHEN** each run resolves its spill threshold
- **THEN** the thresholds equal the documented formula values (2,000, 7,952 and the 16,000 cap), monotonically increasing, and a 32k model resolves to exactly 2,000

#### Scenario: An unknown window keeps the floor and an override wins both ways

- **GIVEN** an unknown or unmapped model and, separately, settings that set `output.spillThresholdTokens` below and above the derived value
- **WHEN** each run resolves its spill threshold
- **THEN** the unknown model uses the 2,000-token floor, and each explicit setting wins over the derived value

### Requirement: Masking tool results

With `AgentHarnessOptions.ToolOutputMask` set, the loop SHALL apply it to every tool result's model-facing text before the result is truncated, so a value that crosses a truncation boundary cannot send a fragment. The masked text SHALL be what enters the history, the emitted `ToolCallResult`, the session entry and the spill file. The mask SHALL be exact-value only: a value Lunate holds is replaced by `[redacted:<name>]`, and a value Lunate does not hold SHALL be left unchanged. A null mask SHALL be identity. The host SHALL supply the same exact-value redactor for session and `--no-session` runs, and the mask SHALL be idempotent with the redaction at rest.

#### Scenario: A known credential never reaches the provider

- **GIVEN** a session whose redactor holds `OPENAI_API_KEY` and a tool that echoes that value
- **WHEN** the result is admitted
- **THEN** the request, the `ToolCallResult` event, the session entry and the spill file carry `[redacted:OPENAI_API_KEY]`, and the raw value appears in none of them

#### Scenario: A value across a truncation boundary is masked before the cut

- **GIVEN** a tool result over the character cap whose known credential value straddles the head or the tail cut
- **WHEN** the result is masked and then truncated
- **THEN** the truncated text carries the marker and no fragment of the value, in the request and in the event

#### Scenario: A no-session run masks too

- **GIVEN** a `--no-session` run on a machine whose environment holds a provider key and a tool that echoes it
- **WHEN** the result is admitted
- **THEN** the request carries the marker, even though no session file exists

#### Scenario: Exact value only

- **GIVEN** a tool result containing a token-shaped string that is not a credential Lunate holds
- **WHEN** the result is admitted
- **THEN** the string is unchanged

### Requirement: Tool exposure and registry declarations

`ITool` SHALL gain an `Exposure` (`Direct`, `ModelOnly`, `Programmatic`, `Deferred`, `Hidden`, default `Direct`) as a default interface member. `ToolRegistry.Declarations` SHALL expose only `Direct` and `ModelOnly` tools to the model; `Deferred` tools are never declared and are discoverable through the run's tool stubs. Nested/programmatic execution SHALL allow `Direct`, `Programmatic` and `Deferred` tools and refuse `ModelOnly` and `Hidden` with an instructing error.

#### Scenario: Hidden and programmatic tools are not declared
- **GIVEN** registered tools with exposures `Direct`, `ModelOnly`, `Programmatic` and `Hidden`
- **WHEN** declarations are built
- **THEN** only `Direct` and `ModelOnly` appear

#### Scenario: The programmatic gate refuses model-only tools
- **GIVEN** a tool with exposure `ModelOnly`
- **WHEN** it is called through `ToolContext.ExecuteToolAsync`
- **THEN** the call is refused with an error naming the exposure

#### Scenario: Deferred tools are callable but never declared
- **GIVEN** a tool with exposure `Deferred`
- **WHEN** declarations are built and the tool is called through `ToolContext.ExecuteToolAsync`
- **THEN** it appears in neither the declarations nor the model's tool list, but the nested call executes and its stub appears in the run's tool stubs

### Requirement: Tool namespaces and annotations
`ITool` SHALL gain optional `Namespace` (`Name`, `Description`, `Instructions`) and `Annotations` (`ReadOnly`, `Destructive`, `Idempotent`, `OpenWorld`; all default false) as default interface members. `ToolRisk` SHALL stay an explicit override; without one it SHALL derive from annotations: a tool that declares `ReadOnly` and neither `Destructive` nor `OpenWorld` SHALL be `ReadOnly`; a tool that declares no annotations, or declares `Destructive` or `OpenWorld`, SHALL be `Execute`; everything else SHALL be `Write`.

#### Scenario: Risk derives from annotations
- **GIVEN** a tool without an explicit risk that declares `ReadOnly`
- **WHEN** its risk is read
- **THEN** it is `ReadOnly`

#### Scenario: An explicit risk wins
- **GIVEN** a tool with an explicit `Execute` risk and `ReadOnly` annotations
- **WHEN** its risk is read
- **THEN** it is `Execute`

#### Scenario: Destructive or open-world work is execute risk
- **GIVEN** a tool without an explicit risk that declares `Destructive`
- **WHEN** its risk is read
- **THEN** it is `Execute`

#### Scenario: An unannotated tool is execute risk
- **GIVEN** a tool without an explicit risk and without annotations
- **WHEN** its risk is read
- **THEN** it is `Execute`

### Requirement: Output schema and structured results
`ITool` SHALL gain an optional `OutputSchema`, and `ToolResult` SHALL gain optional `StructuredContent` and `Usage` members. `Details` stays UI-only; `StructuredContent` travels only where the loop sends it (never as raw model text in v1).

#### Scenario: A tool returns structured content
- **GIVEN** a tool with an `OutputSchema` that sets `StructuredContent`
- **WHEN** it runs
- **THEN** the result carries the structured content next to the output text

### Requirement: Per-tool concurrency
`ITool` SHALL gain a `Concurrency` member (`Parallel`, default, or `Sequential`) pinning the tool's scheduling intent for the parallel executor. The loop SHALL honour it when it schedules a turn's all-read-only batch: `Parallel` calls may run concurrently under the loop's cap, while one `Sequential` call makes the whole batch serial and in call order.

#### Scenario: The default is parallel
- **GIVEN** a tool without a concurrency declaration
- **WHEN** its concurrency is read
- **THEN** it is `Parallel`

#### Scenario: A sequential tool keeps the batch in order
- **GIVEN** a turn whose calls are all read-only but one tool declares `Concurrency = Sequential`
- **WHEN** the loop schedules the batch
- **THEN** it runs the calls one at a time in call order

### Requirement: File mutation queue
`IFileMutationQueue` SHALL serialize read-modify-write mutations per canonical path (`RunAsync(path, mutation, ct)`), with a process-wide `FileMutationQueue.Shared` default and per-platform path comparison. `write` and `edit` SHALL run their read-modify-write inside the queue.

#### Scenario: Concurrent edits on one file both apply
- **GIVEN** two edits with different, unique `old_text`s on the same file, started concurrently
- **WHEN** both complete
- **THEN** both changes are present (serialized, no lost update)

#### Scenario: Different files do not block each other
- **GIVEN** mutations on two different paths
- **WHEN** they run concurrently
- **THEN** neither waits for the other

### Requirement: Nested tool execution
`ToolContext` SHALL gain `RunId`, `CallId`, `ExecuteToolAsync(name, args, ct, onUpdate)` and `Progress`. Nested calls SHALL run through the same registry, argument validation, approval and cancellation as top-level calls; SHALL emit tool events with the nested call id and `ParentToolCallId`; SHALL NOT append to the conversation history; SHALL be refused beyond `MaxNestedToolDepth` (default 5) with an error naming the cap; and SHALL return failures as error results, never exceptions (user cancellation propagates).

#### Scenario: A nested call runs and is observable
- **GIVEN** a tool that calls `ctx.ExecuteToolAsync` for a registered tool
- **WHEN** the run executes
- **THEN** the nested tool runs, its events carry the nested and parent call ids, and the conversation history contains only the outer call's result

#### Scenario: The depth cap is enforced
- **GIVEN** nested calls beyond the configured depth
- **WHEN** the limit is reached
- **THEN** the call is refused with an error naming the cap

#### Scenario: Nested approval is the same approval
- **GIVEN** an approver that denies the nested tool
- **WHEN** the nested call runs
- **THEN** it returns the denial error result and the tool is not executed

### Requirement: C# diagnostics tool

The optional `cs_diagnostics` tool SHALL report compiler errors and warnings for files changed since the last check (default) or for the whole solution, without requiring a full `dotnet build`. In-session mutations SHALL be tracked through the file-change bus as exact marks — a tool edit SHALL be detected even when its content stamp is unchanged — while changes made outside the tool path SHALL be detected by content stamps; after each bash call the workspace's git status SHALL additionally be diffed against the previous scan of the same run and every path that really changed SHALL be published as an exact mark — a same-stamp bash edit to an already-dirty file included — and an already-dirty file SHALL NOT be re-published without a real change (a revert SHALL be published, a commit SHALL NOT); a same-stamp change made by any other out-of-band writer is seen only at the next reload. A change to a project, solution or build-configuration file (`.csproj`, `.sln`, `.slnx`, `Directory.Build.props`, `Directory.Build.targets`, `Directory.Packages.props`, `global.json`) SHALL mark the workspace for a reload on the next call. A file flagged by both the mark and the stamp scan SHALL be refreshed once (one compile, one changed-file count). A refresh SHALL NOT re-flag the refreshed file: the freshness baseline SHALL be re-taken after the refreshed text is applied, so a check with no further edits reports no changed files. A write racing a refresh SHALL NOT be overwritten by the refresh or swallowed by its re-baseline: only a read whose stamp still matches the disk SHALL be applied, and the baseline SHALL be re-taken only when the disk still holds the applied text, recorded as that verified state itself (never a stamp read after the verification). It SHALL be marked read-only and SHALL load the C# backend lazily on first use — no Roslyn or MSBuild assembly SHALL be touched before the first call. Results SHALL carry file, 1-based line and column, severity, code and message, capped with a truncation flag; the tool text SHALL summarize counts and surface actionable statuses (`no SDK`, `restore required`, `no solution`, partial load) instead of raw exceptions. A backend failure SHALL never crash the run.

#### Scenario: An error introduced by an edit is reported

- **GIVEN** a loaded solution copy with clean diagnostics
- **WHEN** a source file is edited to contain a compile error and diagnostics run for changed files
- **THEN** the error is reported with its file and position, and after fixing it diagnostics are clean again

#### Scenario: A bus-delivered edit is reflected without a stamp change

- **GIVEN** a loaded solution copy with clean diagnostics
- **WHEN** a source file is rewritten with different content but an unchanged content stamp and the file-change bus delivers the change
- **THEN** diagnostics report the new state without reloading the workspace

#### Scenario: A project file change reloads the workspace

- **GIVEN** a loaded solution copy
- **WHEN** a project, solution or build-configuration file (`.csproj`, `.sln`, `.slnx`, `Directory.Build.props`, `Directory.Build.targets`, `Directory.Packages.props`, `global.json`) changes and the file-change bus delivers the change
- **THEN** the next diagnostics call reloads the workspace once before reporting

#### Scenario: An edit during a load is not lost

- **GIVEN** a workspace whose first load is in flight
- **WHEN** a tool edit arrives through the bus before the load completes
- **THEN** the load completes and the edit is reflected in the next diagnostics call

#### Scenario: A file flagged by both paths is refreshed once

- **GIVEN** a loaded solution copy where a file is flagged by both the bus mark and the stamp scan
- **WHEN** diagnostics run for changed files
- **THEN** the file is reported once (one changed-file count)

#### Scenario: No SDK is a clear message

- **GIVEN** a machine where no .NET SDK can be located
- **WHEN** `cs_diagnostics` runs
- **THEN** the result explains the missing SDK instead of throwing

#### Scenario: Missing restore is caught before compiling

- **GIVEN** a project whose `obj/project.assets.json` is absent
- **WHEN** diagnostics run
- **THEN** the result asks for `dotnet restore` with the project path instead of the diagnostics avalanche

#### Scenario: Partial loads are surfaced

- **GIVEN** a solution with unsupported projects or broken references
- **WHEN** it loads
- **THEN** the load result is partial, carries bounded failure details, and diagnostics still work for the loaded projects

#### Scenario: Assemblies load only on first call

- **GIVEN** a process that has constructed the tool but never executed it
- **WHEN** loaded assemblies are inspected
- **THEN** no `Microsoft.CodeAnalysis.*` or `Microsoft.Build.*` assembly is loaded yet

#### Scenario: A refreshed file stays clean on the next check

- **GIVEN** a loaded solution copy with clean diagnostics
- **WHEN** a source file is edited, diagnostics run for changed files, and diagnostics run again with no further edits
- **THEN** the first run reports the file as changed and the second reports no changed files

#### Scenario: A write racing a refresh is neither overwritten nor swallowed

- **GIVEN** a loaded solution copy
- **WHEN** a source file is written while a refresh is reading it, and diagnostics run again
- **THEN** the racing write remains on disk and the next run reports the file as changed

#### Scenario: A same-stamp bash edit is marked and refreshes without a reload

- **GIVEN** a loaded solution copy with clean diagnostics and a bash call that rewrote a source file with different content but an unchanged content stamp
- **WHEN** the next diagnostics call runs for changed files
- **THEN** the new state is reported without reloading the workspace

#### Scenario: An already-dirty file is not re-published by an unrelated bash call

- **GIVEN** a workspace with a file that was already dirty when the run's first bash call baselined
- **WHEN** a later bash call changes a different file
- **THEN** only the different file is published; the already-dirty file is not re-flagged

#### Scenario: A cancelled bash call is still scanned

- **GIVEN** a bash call cancelled mid-command that had already written a file
- **WHEN** the cancellation propagates
- **THEN** the change is still published before the cancellation surfaces

### Requirement: C# symbol lookup tool
The optional `cs_find_symbol` tool SHALL find definitions for a type, member or namespace name in the loaded solution and return their signature and source location (file, 1-based line and column), without grepping. It SHALL be read-only, SHALL load the C# backend lazily on first use, and SHALL reuse the diagnostics tool's load statuses (`no SDK`, `restore required`, `no solution`, partial load) as actionable messages. Matches SHALL be deterministic (stable ordering), bounded with a truncation flag, and SHALL mark metadata-only symbols (no source location) distinctly. An unknown name SHALL produce an empty result with a short hint, never an error.

#### Scenario: A type is found with its signature and location
- **GIVEN** a loaded fixture solution containing a known type
- **WHEN** `cs_find_symbol` searches for its name
- **THEN** the match carries the file, 1-based line and column, and the pinned signature format

#### Scenario: Overloads and partial types return every definition
- **GIVEN** a fixture with an overloaded method and a partial type
- **WHEN** the method name or partial type name is searched
- **THEN** each definition is listed as a separate match in stable order

#### Scenario: Unknown names are not errors
- **GIVEN** a loaded solution
- **WHEN** a name that does not exist is searched
- **THEN** the result is empty with a hint, and the tool reports success

#### Scenario: Load statuses carry through
- **GIVEN** no solution or a missing SDK
- **WHEN** `cs_find_symbol` runs
- **THEN** the result explains the condition the same way `cs_diagnostics` does

### Requirement: C# references tool
The optional `cs_find_references` tool SHALL list all source references (usage locations; declaration sites excluded and reported separately) for an exactly resolved symbol — a simple name only when unique, a dotted container path for disambiguation — with file, 1-based line and column, bounded with a truncation flag. Ambiguous names SHALL return candidates with a disambiguation hint, never a guess; metadata-only symbols SHALL return an explanatory message rather than an error; the tool SHALL be read-only.

#### Scenario: References across projects are found
- **GIVEN** a loaded multi-project fixture and a symbol used in both projects
- **WHEN** `cs_find_references` searches for it
- **THEN** usage locations from both projects are listed in stable order, the declaration is reported once separately, and a second run is identical

#### Scenario: Ambiguity is a hint, not a guess
- **GIVEN** two types with a member of the same simple name
- **WHEN** the simple name is searched
- **THEN** the result lists candidates with a hint to use a dotted path, and no references

### Requirement: C# outline tool
The optional `cs_outline` tool SHALL list one file's types and member signatures without bodies — kind, container path, name, declaration signature and 1-based line, in source order, bounded with a truncation flag — and SHALL NOT require a loaded solution (syntax-level; works when no solution or SDK is available). A missing or unreadable file SHALL return an actionable message, never an error.

#### Scenario: A big file gets a cheap outline
- **GIVEN** a source file with nested types and mixed members
- **WHEN** `cs_outline` runs for it
- **THEN** signatures carry no body text, nesting is visible via container paths, and results are in source order

#### Scenario: Outline works without a solution
- **GIVEN** a backend with no loadable solution
- **WHEN** a file under the root is outlined
- **THEN** the outline is produced (no solution required) while statuses elsewhere stay unchanged

### Requirement: C# rename tool
The optional `cs_rename` tool SHALL compute a solution-wide rename plan for a resolved symbol — per-file, bounded occurrence lists with before/after text and totals, deterministic order — and SHALL NOT modify any file or the workspace: the plan is applied only through the existing edit/approval path. `newName` SHALL be validated as a legal C# identifier; ambiguous names SHALL return candidates; metadata targets SHALL return a message; the tool SHALL be read-only and its text SHALL state that nothing was changed.

#### Scenario: Rename is planned, disk untouched
- **GIVEN** a loaded fixture with a symbol used in two projects
- **WHEN** `cs_rename` plans a rename
- **THEN** the plan lists both files with expected occurrences, and the fixture tree is byte-identical afterwards

#### Scenario: Invalid new names are rejected with guidance
- **GIVEN** a legal target symbol
- **WHEN** `newName` is not a legal C# identifier
- **THEN** the result explains why with no plan produced

### Requirement: Bash tool
The `bash` tool SHALL run a single non-interactive command through the platform's resolved shell, in the workspace root, with stdout and stderr captured separately, output decoded as UTF-8, both streams bounded with an explicit cap marker, and the exit code surfaced in the result (culture-invariant). The resolved shell SHALL be started detached from the terminal as the `process-isolation` capability specifies — on POSIX in a new session with no controlling terminal, stdin at `/dev/null` (or the line-pump answer pipe when the run answers lines) and stdout/stderr on captured pipes. The tool SHALL be marked `Execute` risk so the approval policy applies, its description SHALL name the resolved shell and dialect, and a missing shell SHALL produce a clear error result rather than a partial run. On timeout (default 120 s) or cancellation the process tree SHALL be terminated, children before parents (the mechanism is platform-specific: `ps`-walk + SIGKILL on POSIX, job-object tree kill on Windows); cancellation SHALL rethrow `OperationCanceledException`; `IsError` SHALL be true for non-zero exits, timeouts and spawn failures. The tool SHALL accept an optional `background` boolean (default `false`); when it is `true` the call SHALL start the command without waiting and return the job id immediately, and the `background` value SHALL be a boolean or the result SHALL be an error naming the argument.

#### Scenario: Shell resolution follows the platform table
- **GIVEN** a Windows machine with Git Bash installed
- **WHEN** the shell is resolved
- **THEN** Git Bash wins with bash-dialect invocation, `C:\Windows\System32\bash.exe` is never selected, and the order falls through pwsh 7, Windows PowerShell, cmd only when earlier shells are absent

#### Scenario: A timeout kills the whole tree
- **GIVEN** a command that spawns a long-lived child
- **WHEN** the timeout expires
- **THEN** the result reports the timeout and neither the command nor its child remains alive

#### Scenario: Cancellation kills the tree and propagates
- **GIVEN** a running command
- **WHEN** the call's token is cancelled
- **THEN** the tree is killed and an `OperationCanceledException` is raised

#### Scenario: A cancelled call leaves the session terminal untouched
- **GIVEN** an interactive session running a `bash` call with an interactive child inside it
- **WHEN** the call is cancelled from the key reader
- **THEN** the whole tree is gone, the session's termios is unchanged, and keys typed afterwards reach the session, never the dead child

#### Scenario: UTF-8 and exit codes round-trip
- **GIVEN** a command emitting non-ASCII text and exiting non-zero
- **WHEN** it runs
- **THEN** the output carries the text intact and the result shows the exit code with `IsError` true

#### Scenario: Output is bounded
- **GIVEN** a command producing more than the capture cap
- **WHEN** it runs
- **THEN** the captured output ends with the cap marker and memory stays bounded

#### Scenario: A background call returns a job id without waiting
- **GIVEN** a command that would run past the turn's patience
- **WHEN** `bash` is called with `background: true`
- **THEN** the call returns promptly with a job id and the command keeps running

### Requirement: Bash guard
A `bash` command SHALL run wrapped in a guard profile, not a jail: writes under the state root (`LUNATE_HOME`, default `~/.lunate`) and under the install prefix SHALL be denied at the OS level, `auth.json` under the state root SHALL be read-denied, and every other access SHALL keep its ordinary behaviour (normal work inside and outside the workspace survives the guard). The mechanism is per platform: `sandbox-exec` on macOS, `bwrap` on Linux with `setpriv`'s Landlock rules as the Linux fallback; Windows has no mechanism. Every resolution SHALL run the mechanism once before use, so "installed" cannot stand in for "working": when the mechanism cannot start — including the AppArmor restriction of unprivileged user namespaces on Ubuntu 23.10+ — the report SHALL carry the probe's output and the restriction's name, and the command SHALL run unconfined behind a visible notice. When the process already runs inside a sandbox, so that applying a nested profile is refused (`sandbox_apply: Operation not permitted`), the report SHALL instead say that the process already runs inside a sandbox, that the guard's own rules (the state root, the install prefix and `auth.json`) are not applied, and that the outer sandbox still applies; it SHALL NOT state that the command runs unconfined. When a mechanism enforces less than the profile, the resolution SHALL report that instead of falling back silently. A command whose redirection would write a denied target SHALL be refused before the spawn with a result naming the guard and its mechanism; a failed command that touched a denied target and ended in a filesystem denial SHALL carry a hint that names the guard, marked as best-effort. The guard SHALL be enabled by default. A `bashGuard` settings value of `false` SHALL disable wrapping and probing, and the tool result SHALL explicitly state that the guard is disabled. On startup, while the guard is enabled, Lunate SHALL warn once if a pre-existing hardlink under the state root has a link outside that root, naming a path under the state root. The resolved mechanism and probe state SHALL be available to `/context` and the welcome session header: the mechanism SHALL be one of `sandbox-exec`, `bwrap`, `landlock` or `none`; the probe state SHALL report success, failure or not run. `/context` SHALL show both values, and the header SHALL show the same fact in short form.

#### Scenario: A state-root write is refused and never lands
- **GIVEN** a guarded shell (the mechanism resolved and probed)
- **WHEN** a command redirects into a file under the state root
- **THEN** the result is an error naming the guard and its mechanism, and the file does not exist

#### Scenario: A normal command is untouched
- **GIVEN** a guarded shell
- **WHEN** a command writes inside the workspace, reads its tools, or starts a child
- **THEN** the command behaves as it would unguarded, apart from the wrapping cost

#### Scenario: Reading auth.json is denied
- **GIVEN** a guarded shell and credentials under the state root
- **WHEN** a command reads `auth.json`
- **THEN** the read fails with a filesystem denial (or sees the guard's substitute), the result carries the guard hint, and the secret's text does not reach the result

#### Scenario: normal access survives outside the denied targets
- **GIVEN** a guarded shell
- **WHEN** a command reads a file or a directory that is not a denied target
- **THEN** the access succeeds under every mechanism, the Landlock fallback included

#### Scenario: A compliant command that fails a filesystem gate names the guard
- **GIVEN** the tool result failed with a filesystem denial and the command touched a denied target
- **WHEN** the result is composed
- **THEN** a best-effort hint naming the guard and mechanism is appended

#### Scenario: An unavailable mechanism is reported, never assumed
- **GIVEN** a Linux host where user namespaces are restricted (`apparmor_restrict_unprivileged_userns=1`)
- **WHEN** the first bash command resolves the guard and the mechanism's probe fails
- **THEN** the result names the restriction and the probe's output, states the command runs unconfined, and the same command still produces its honest result

#### Scenario: A nested sandbox is reported as such, not as unconfined
- **GIVEN** a macOS process that already runs inside a sandbox, so `sandbox-exec` cannot apply a nested profile (`sandbox_apply: Operation not permitted`)
- **WHEN** the guard resolves its mechanism for the session
- **THEN** the report says the process already runs inside a sandbox and carries the probe's output, states that the guard's own state-root, install-prefix and `auth.json` rules are not applied while the outer sandbox still applies, does not state that the command runs unconfined, and is emitted once per session rather than once per command

#### Scenario: A pre-existing hardlink outside the state root is warned once
- **GIVEN** the state root contains a file whose filesystem link count exceeds the number of links found under that root
- **WHEN** Lunate starts with the bash guard enabled
- **THEN** one warning for the process names a path under the state root

#### Scenario: Links wholly inside the state root are not reported as an escape
- **GIVEN** a file has multiple hardlinks, all of which are under the state root
- **WHEN** the startup hardlink scan runs
- **THEN** no external-hardlink warning is emitted

#### Scenario: The guard defaults on and can be disabled visibly
- **GIVEN** settings with no `bashGuard` value, or with `bashGuard` set to `false`
- **WHEN** a bash command runs
- **THEN** the guard is active by default; with `false`, the command runs without wrapping or probing and its result says the guard is disabled

#### Scenario: The resolved mechanism and probe state are shared with context surfaces
- **GIVEN** the guard has resolved and probed its mechanism for an interactive session
- **WHEN** the welcome header is rendered and `/context` is requested
- **THEN** `/context` reports the normalized mechanism and whether its probe succeeded, and the header carries the same fact in short form

#### Scenario: A disabled guard reports that no probe ran
- **GIVEN** `bashGuard` is `false`
- **WHEN** the welcome header is rendered and `/context` is requested
- **THEN** both report mechanism `none` and probe state `not run`, and the header identifies the disabled guard

### Requirement: Tool stubs

`Lunate.Agent` SHALL provide typed stub generation from a tool's JSON schemas: `ToolStubs.Describe(ITool)` SHALL derive a `ToolStub` — the model-facing name, description, typed parameters (name, type, required flag, description, raw default text, enum values) and whether the tool declares an `OutputSchema` — from the tool's `ParametersSchema`. Each parameter's JSON Schema `type` SHALL map to a documented type name (`string`, `number`, `integer`, `boolean`, `array`, `object`, `enum`, `any`); `required` SHALL come from the schema's `required` array; constructs the mapping does not recognise SHALL degrade to `any` rather than fail, and an absent or non-object schema SHALL yield zero parameters. `AgentHarness` SHALL stamp every run-built `ToolContext` with `ToolStubs`: the stubs of the run's programmatically callable tools (`Direct`, `Programmatic` and `Deferred` exposure) in registration order — never `ModelOnly` or `Hidden` — and the property SHALL be null outside a run, like the other per-run seams.

#### Scenario: Stubs mirror the declared schema

- **GIVEN** a tool whose parameter schema has required and optional properties, an enum and a default, plus one unrecognised construct
- **WHEN** its stub is described
- **THEN** parameters carry the mapped types, required flags, enum values, descriptions and defaults in declaration order, and the unrecognised construct degrades to `any`

#### Scenario: The stamped list is the callable set

- **GIVEN** a run whose registry holds tools of every exposure
- **WHEN** a tool reads `ToolContext.ToolStubs`
- **THEN** it contains the `Direct`, `Programmatic` and `Deferred` tools in registration order, and no `ModelOnly` or `Hidden` tool

#### Scenario: No run, no stubs

- **GIVEN** a `ToolContext` built outside a run
- **WHEN** `ToolStubs` is read
- **THEN** it is null

### Requirement: Optional search tools

When configured, the optional read-only search tools SHALL be registered beside the core set: `grep` (regex search with `path`, `glob`, `case_sensitive` and `max_results` of 100 default / 500 cap, using the ripgrep binary when present and an internal walker otherwise, both honouring `.gitignore` and skipping binary files), `find` (glob matching with `path`, `type` of `file` or `dir`, 100/500 bounds, case-insensitive on Windows and macOS, case-sensitive on Linux), `ls` (one directory listing with `path` and `depth` of 1 default / 3 max, directories first then files, `.git` always skipped) and `semantic_search` (the embeddings-backed repo search the `semantic-search` capability specifies; it is registered only when an embeddings profile also resolves). `grep`, `find` and `ls` SHALL refuse a path outside the workspace exactly as `read` does; all four SHALL require no approval, SHALL follow no directory symlink and SHALL route their output through the existing truncation path, whose marker states the cap when a total-byte cap cut the result. Their results SHALL name what was searched. When a result-count cap cut the result, `grep`, `find` and `ls` SHALL end with `[N more matches]`, `[N more files]` and `[N more entries]` respectively (singular for one), and `semantic_search` SHALL end with `[N shown; more matching regions exist, raise max_results for more]`; `semantic_search`'s own 8 KiB total-byte cap SHALL use the shared search-output truncation marker, `[search output capped at 8192 bytes]`. When the configured list is empty — the default — none SHALL be registered, and the tool set SHALL be exactly the core set.

#### Scenario: Nothing extra by default

- **GIVEN** a settings file without `tools.extra`
- **WHEN** the harness is built
- **THEN** only the core tools are registered and no `grep`, `find`, `ls` or `semantic_search` exists

#### Scenario: A configured list registers exactly its tools

- **GIVEN** `tools.extra` set to `["grep", "ls"]`
- **WHEN** the harness is built
- **THEN** `grep` and `ls` are registered, `find` is not, and a `bash` name in the list is rejected with the accepted values

#### Scenario: semantic_search needs both the name and a profile

- **GIVEN** `tools.extra` set to `["semantic_search"]` and no resolvable `usages.embeddings`
- **WHEN** the harness is built
- **THEN** `semantic_search` is not registered and the model is offered no tool that cannot run

#### Scenario: grep honours gitignore and the cap

- **GIVEN** a workspace whose `.gitignore` excludes `bin/` and one file with 600 matching lines
- **WHEN** `grep` runs with a 100 default
- **THEN** nothing from `bin/` appears, exactly 100 matches are returned and the result ends with `[500 more matches]`

#### Scenario: semantic_search states the count cap in its own words

- **GIVEN** an index with three matching regions
- **WHEN** `semantic_search` runs with `max_results: 2`
- **THEN** exactly two regions are rendered and the result ends with `[2 shown; more matching regions exist, raise max_results for more]`

#### Scenario: semantic_search states its total-byte cap

- **GIVEN** a rendered semantic search result that exceeds the 8 KiB output bound
- **WHEN** `semantic_search` bounds the result
- **THEN** the output stays within 8 KiB and carries `[search output capped at 8192 bytes]`

#### Scenario: A path outside the workspace is refused

- **GIVEN** a `grep` call with `path: "../.."`
- **WHEN** the workspace checks it
- **THEN** the call is refused naming the path, the resolved target and the allowed roots, and no file is read

#### Scenario: ls skips .git at every depth

- **GIVEN** a repository root and `depth: 3`
- **WHEN** `ls` renders the tree
- **THEN** no `.git` entry appears and directories precede files at each level

### Requirement: Writes preserve the user's file

The write and edit tools SHALL preserve the file they change: an existing file keeps its dominant line ending and its byte-order mark, and a file with mixed endings is unified to the dominant one. A new file SHALL follow `.editorconfig` for its directory, then `.gitattributes`, else the platform default. Neither tool SHALL rewrite an untouched part of a file to a different line ending.

#### Scenario: A CRLF file stays CRLF
- **GIVEN** a file whose lines end with CRLF
- **WHEN** the write tool replaces its content
- **THEN** every line still ends with CRLF

#### Scenario: A byte-order mark survives a rewrite
- **GIVEN** a file that begins with a UTF-8 byte-order mark
- **WHEN** the edit tool changes one line
- **THEN** the mark is still there and the file's other bytes are unchanged

#### Scenario: A new file follows the project's convention
- **GIVEN** a directory whose `.editorconfig` sets `end_of_line = lf` on a machine whose default is CRLF
- **WHEN** the write tool creates a file there
- **THEN** the file uses LF

#### Scenario: A mixed file is unified, not multiplied
- **GIVEN** a file with both CRLF and LF lines, mostly CRLF
- **WHEN** the edit tool changes one line
- **THEN** the result uses CRLF throughout and the change is reported as the edit's own

### Requirement: High-risk calls are never auto-approved

A tool call SHALL be high-risk when it runs `lunate trust`, `lunate install` or `lunate uninstall` through the bash tool; when a bash command, write or edit targets the state root (`LUNATE_HOME`, default `~/.lunate`), resolving the configured value rather than matching the literal `~`; or when a Docker or Podman `run` command bind-mounts the state root (or a path beneath it) from the host, including `-v`/`--volume` and `--mount type=bind,source=…` forms. A high-risk call SHALL always ask the user under the ask and auto-edit policies, and SHALL NOT be allowed by an allowlist, by a remembered allow-always grant, or by a future decision model. Under `--yolo` the approval panel is off by design; in that mode the CLI SHALL print at startup that it disables the approval boundary, and the call runs without a panel.

#### Scenario: `lunate trust` through the bash tool asks under auto-edit
- **GIVEN** an interactive session under the auto-edit policy
- **WHEN** the model runs `lunate trust --yes` through the bash tool
- **THEN** the approval panel is shown and the command runs only if the user allows it

#### Scenario: A write inside the state root asks under auto-edit
- **GIVEN** an interactive session under the auto-edit policy
- **WHEN** the model writes a file under `LUNATE_HOME`
- **THEN** the approval panel is shown even though the write tool is otherwise allowed to run

#### Scenario: A remembered grant does not cover a high-risk call
- **GIVEN** a session where the user chose allow-always for the bash tool
- **WHEN** the model runs `lunate install` through it
- **THEN** the panel is shown again

#### Scenario: `--yolo` announces that the boundary is off
- **GIVEN** a run started with `--yolo`
- **WHEN** it starts
- **THEN** it prints one line saying the approval boundary is disabled

#### Scenario: Docker bind-mounting the state root asks for approval
- **GIVEN** an interactive session under the auto-edit policy
- **WHEN** the model runs Docker with `run -v <state-root>:/state`
- **THEN** the call is high-risk and the approval panel is shown

#### Scenario: Podman bind-mounting the state root with --mount asks for approval
- **GIVEN** an interactive session under the auto-edit policy
- **WHEN** the model runs Podman with `run --mount type=bind,source=<state-root>,target=/state`
- **THEN** the call is high-risk and the approval panel is shown

#### Scenario: An ordinary container volume is not high-risk for the state-root rule
- **GIVEN** an interactive session under the auto-edit policy
- **WHEN** the model runs Docker or Podman with a host source outside the state root
- **THEN** the call is not high-risk under the container-mount rule

### Requirement: Ask the user for a decision

The harness SHALL expose an `ask_user` tool for decisions that belong to the user wherever the mode can present a question — the interactive session and ACP — and SHALL withhold it from a print (`-p`) run, which has nobody to ask (`print-mode` owns that set). Its hand-authored schema SHALL accept 1–4 questions, each with a short header, 2–4 options whose labels have one-line descriptions, single- or multi-select mode, at most one optional recommended option, and a free-text response path. The question fields SHALL map to the MCP form-elicitation model (`message` plus a flat `requestedSchema` object of primitive fields and enum choices) without private protocol extensions, so both inputs use the same normalized question interaction. A recommended option SHALL be first and visibly marked, but SHALL NOT be treated as an answer until the user submits it. The result SHALL preserve each question's chosen option label or labels and any entered text; it SHALL distinguish an answered response from a skipped or unavailable one.

#### Scenario: A user answers several questions with labels and text

- **GIVEN** the model asks two valid questions, one single-select and one multi-select
- **WHEN** the user chooses labels and adds free text to either answer
- **THEN** the result associates the chosen labels and text with their question headers

#### Scenario: A recommended option is displayed first without being accepted

- **GIVEN** one option is marked recommended
- **WHEN** the question is presented
- **THEN** that option is first and marked recommended, and the result remains unanswered until submission

#### Scenario: Free text is available with selected options

- **GIVEN** a question with labelled options
- **WHEN** the user supplies custom text, with or without selecting options
- **THEN** the result includes the text and any selected labels without substituting one for the other

#### Scenario: Invalid question counts and option counts are rejected

- **GIVEN** a request with no questions, more than four questions, fewer than two options, or more than four options
- **WHEN** `ask_user` is called
- **THEN** it returns an instructing tool error and presents no prompt

#### Scenario: A print run has no question tool

- **GIVEN** a print run
- **WHEN** its registry is read and its model calls `ask_user`
- **THEN** the registry holds no `ask_user` and the call is the loop's unknown-tool error, not a question

### Requirement: Question wording is for user-owned decisions

The `ask_user` tool description SHALL tell the model to ask only for decisions that belong to the user, SHALL discourage asking permission to proceed, and SHALL discourage asking for facts the model can discover with its tools.

#### Scenario: The tool description limits when to ask

- **GIVEN** the model reads the `ask_user` description
- **WHEN** it considers asking permission to continue or asking for information it can discover itself
- **THEN** the description directs it not to use `ask_user` for either purpose

### Requirement: Question answers never approve tools

The `ask_user` call SHALL use the question interaction instead of the tool-approval path. Its answer SHALL be information only and SHALL NOT create, satisfy, or modify a pending tool approval, an approval policy, or a remembered approval grant; tool approvals SHALL remain on their separate approval path.

#### Scenario: Asking a question does not ask permission to ask

- **GIVEN** an interactive run using the normal ask approval policy
- **WHEN** the model calls `ask_user`
- **THEN** the question picker opens without a tool-approval prompt

#### Scenario: An affirmative answer does not authorize a command

- **GIVEN** the user answers `Yes` to an `ask_user` question and the model then calls `bash`
- **WHEN** the command reaches the approval boundary
- **THEN** the normal approval prompt is presented for the command and the command has not run

### Requirement: Subagents cannot ask the user

In v1, `ask_user` SHALL NOT be exposed to a subagent run, and a subagent question SHALL NOT be bubbled to the parent run's user interaction.

#### Scenario: A subagent cannot call the question tool

- **GIVEN** a subagent run whose parent has `ask_user` available
- **WHEN** the subagent inspects its callable tools or attempts `ask_user`
- **THEN** the tool is unavailable, no question is presented, and no question is forwarded to the parent

### Requirement: Concise tool results

A tool whose model-facing answer is a projection of a larger transcript SHALL set `ToolResult.FullOutput` to the transcript and return the answer in `Output`. The loop SHALL spill the masked `FullOutput` and append a pointer to the answer; it SHALL NOT derive concision from the content, rewrite the answer, or drop `FullOutput` when the result is an error. A `FullOutput` equal to `Output` SHALL behave as if it were absent. Without a session the loop SHALL append the bounded `FullOutput` after the answer so no text is silently lost.

#### Scenario: A transcript-heavy command sends its answer

- **GIVEN** a `bash` call that prints 20,000 characters to stdout and one failure line to stderr
- **WHEN** the result is admitted
- **THEN** the request carries stderr, the exit footer and the pointer (under 400 estimated tokens), and the spill file carries the full stdout and stderr

#### Scenario: The loop does not guess the answer

- **GIVEN** a tool whose `Output` contains a line resembling an error while its `FullOutput` holds the rest
- **WHEN** the result is admitted
- **THEN** the request carries exactly the tool's `Output` (masked) and the pointer; the loop adds no line of its own choosing

#### Scenario: An equal full output is absent

- **GIVEN** a tool that sets `FullOutput` to the same text as `Output`
- **WHEN** the result is admitted
- **THEN** no spill file is written and the result behaves as before

#### Scenario: Without a session nothing is lost

- **GIVEN** a `--no-session` run and a tool that sets a large `FullOutput`
- **WHEN** the result is admitted
- **THEN** the request carries the answer and the bounded transcript with the count-only marker, and no pointer to a file that does not exist

### Requirement: Stale reads

The loop SHALL keep one read ledger per harness, covering the history it carries, and SHALL stamp a view of it into each run's `ToolContext`. A successful text `read` SHALL record the canonical path, a SHA-256 digest of the file's LF-normalised text and the tool call id. The newest read of a path SHALL be the live version; every earlier read result of that path SHALL be superseded. `edit` and `write` SHALL compare the digest of the text they read (inside the file mutation queue) with the live version and SHALL refuse with an instructing error result when the live version was invalidated by a published mutation (from the file tools or bash) or when the digest differs because the file changed out of band. An `edit` retried over the excerpt its last refusal handed out SHALL apply instead of being refused: the exact match SHALL lie inside that excerpt, and the file SHALL still be the version the excerpt was taken from, so the licence covers exactly the lines the model was shown and nothing else; such a result SHALL say the file had changed after the last read. Every other stale `edit` SHALL be refused, one that matches only a normalized or indent tier included. The refusal SHALL name the path and say the file changed after the last read. `edit`'s refusal SHALL also carry the current text around the target — the lines the edit would touch in the file as it now stands, with their line numbers in the format `read` numbers lines — and tell the model to base `old_text` on them and retry, so the retry costs no read step first; the target SHALL be the match the edit selected, `start_line`'s narrowing included, or the closest region when the tiers found nothing, and an `old_text` that still matches several places SHALL keep its ambiguity — every match's start line listed, no excerpt handed out and the model told to re-read — instead of one candidate's excerpt. When nothing in the current file resembles `old_text`, `edit`'s refusal SHALL instead tell the model to re-read and base `old_text` on the current text, as `write`'s refusal SHALL always do for the content it is given. A path with no read record SHALL NOT be refused, and tools executed outside a run SHALL keep today's behaviour. On resume the ledger SHALL be seeded from the loaded history with unknown versions, so the first edit of a previously read path requires a re-read. Superseded read results SHALL be replaced in the in-memory history that builds the next request by a one-line notice naming the path, so the request and the compaction estimate both see it; the session file SHALL keep the original entry.

#### Scenario: An edit based on a read before the edit is refused

- **GIVEN** a run that read a file and then edited it successfully
- **WHEN** the model edits the same file again with the text that edit already replaced
- **THEN** the second edit is refused, the message names the path and says it changed after the last read, and the file is untouched

#### Scenario: A stale edit refusal carries the current excerpt

- **GIVEN** a run that read a file which then changed, and an `old_text` from the read that no longer matches the file exactly
- **WHEN** the model edits the file
- **THEN** the refusal carries the current lines around the target with their line numbers, and an edit of that text against the excerpt succeeds in the next call without a `read` in between

#### Scenario: The stale excerpt follows start_line's choice

- **GIVEN** a stale `old_text` that matches several places in the current file and a `start_line` within 3 lines of exactly one of them
- **WHEN** the model edits the file
- **THEN** the refusal carries that match's current lines with their line numbers, and an edit of that text retried with the same `start_line` applies there without a `read` in between

#### Scenario: A stale edit that stays ambiguous hands out no excerpt

- **GIVEN** a stale `old_text` that matches several places in the current file with no `start_line` narrowing to one of them
- **WHEN** the model edits the file
- **THEN** the refusal names the path, says it changed after the last read, lists every match's start line and asks for a re-read, and none of the candidates is licensed

#### Scenario: An exact match outside the excerpt is still refused

- **GIVEN** a stale edit whose refusal handed out the target's lines, and an `old_text` that matches the current file exactly elsewhere
- **WHEN** the model edits the file with that other text
- **THEN** the edit is refused, because the licence covers the excerpt's lines and no others

#### Scenario: The excerpt licenses nothing after a further change

- **GIVEN** a stale edit whose refusal handed out the target's lines, and the file changed again since
- **WHEN** the model retries with the excerpt's text
- **THEN** the edit is refused with the refusal for the newer version, because the excerpt was taken from an older one

#### Scenario: A stale edit whose text only matches a fuzzy tier is refused

- **GIVEN** a run that read a file which then changed, and an `old_text` that matches the current file only after normalization or re-indentation
- **WHEN** the model edits the file
- **THEN** the edit is refused with the numbered current excerpt and the file is unchanged

#### Scenario: A stale edit with nothing resembling the target asks for a re-read

- **GIVEN** a run that read a file which then changed beyond recognition
- **WHEN** the model edits it with the old text
- **THEN** the refusal names the path, says it changed after the last read and tells the model to re-read

#### Scenario: A re-read allows the edit

- **GIVEN** a refused stale edit
- **WHEN** the model reads the file again and retries with the current text
- **THEN** the edit succeeds

#### Scenario: An out-of-band change is caught

- **GIVEN** a read and a change written by a process that publishes no file-change event
- **WHEN** the model edits using the pre-change text
- **THEN** the digest mismatch refuses the edit with the same instructing message

#### Scenario: The stale copy leaves the request

- **GIVEN** a run that read 2,000 lines and then edited the file
- **WHEN** the next request is built
- **THEN** the old read result is a one-line stale notice, the session entry still holds the original text, and the request is at least 4,000 estimated tokens smaller

#### Scenario: Resume requires one re-read

- **GIVEN** a resumed session whose history contains a read of a file
- **WHEN** the model edits that file before reading it again
- **THEN** the edit is refused and asks for a re-read

#### Scenario: A never-read path is unchanged

- **GIVEN** a run that has not read a file
- **WHEN** the model edits it with text that matches
- **THEN** the edit succeeds exactly as before

### Requirement: Todo planning tool

The core tool set SHALL include a `todo` tool that lets the model record and replace one short plan for the current session. Its arguments SHALL be one object with an `items` array; each item SHALL carry a non-empty `text` and a `status` of `pending`, `in_progress` or `done`. A call SHALL replace the whole previous list, an empty array SHALL clear the list, and the list SHALL hold at most 20 items. At most one item SHALL be `in_progress`; a second one SHALL be refused with an actionable error telling the model to mark exactly one item in progress. An item with no text, an unknown status, more than 20 items, or an unknown argument SHALL be refused with an error naming what failed and what to send instead. A successful call SHALL return a short model-facing summary of the item counts and SHALL emit one `TodoUpdated` event carrying the complete new list. The tool SHALL be read-only, SHALL require no approval, and SHALL be registered beside the core file and bash tools in every harness that offers the mode's interactive tool set — the interactive session and ACP — and in their child runs. A print (`-p`) run SHALL withhold it: the plan exists to be watched, and nobody watches a print run (`print-mode` owns that set).

#### Scenario: A call creates the list

- **GIVEN** a session with no todo list
- **WHEN** the model calls `todo` with three items, one of them `in_progress`
- **THEN** the call succeeds, its result names the item counts, and one `TodoUpdated` event carries all three items

#### Scenario: A second call replaces the whole list

- **GIVEN** a todo list from an earlier call
- **WHEN** the model calls `todo` with a different list
- **THEN** the new list replaces the old one in the event, and no item from the old list remains

#### Scenario: More than one item in progress is refused

- **GIVEN** two items marked `in_progress`
- **WHEN** the model calls `todo`
- **THEN** the call is an error naming the one-in-progress rule, no `TodoUpdated` event is emitted, and the previous list stays current

#### Scenario: An empty list clears the plan

- **GIVEN** a todo list with items
- **WHEN** the model calls `todo` with an empty `items` array
- **THEN** the call succeeds, emits an empty `TodoUpdated` list, and the live area stops showing a plan

#### Scenario: Invalid items are refused with guidance

- **GIVEN** an item with blank text, an unknown status, or a list longer than 20 items
- **WHEN** the model calls `todo`
- **THEN** the call is an error that names the offending item and the accepted shape, and no list is emitted

#### Scenario: The tool needs no approval

- **GIVEN** the default `ask` approval policy
- **WHEN** the model calls `todo`
- **THEN** the call runs without an approval prompt and changes no workspace file

#### Scenario: A print run has no todo tool

- **GIVEN** a print run and an interactive session composed from the same workspace and settings
- **WHEN** each registry is read
- **THEN** the interactive session holds `todo` and the print run's registry does not, so a print model's call to it is the loop's unknown-tool error

### Requirement: Remember project notes

The core tool set SHALL include `remember`, a write-risk tool that appends one durable project note. Its only argument SHALL be `note`, a non-empty single-line string; it SHALL take no path, so its target is never caller-chosen. It SHALL append the note as one Markdown bullet to `LUNATE.md` at the repository root, or at the worktree root when the repository root is not an ancestor of the worktree. A new file SHALL begin with a `# Project notes` heading; an existing file SHALL keep every byte it already has, gaining only a final line ending when it lacks one plus the new bullet. The append SHALL preserve the file's existing line endings and byte-order mark, or follow the project convention for a new file. On success it SHALL emit the normal file-change notification and a result naming the file, whether it was created, and its size against the budget.

The notes file SHALL hold at most 8,000 characters. An append that would exceed the budget SHALL be refused with an instructing error naming the current size, the budget and the way to proceed, and the file SHALL remain byte-identical. An empty or multi-line note, an unknown argument, or a note that alone cannot fit SHALL be refused without a write. The tool SHALL never write a global or user-level notes file.

#### Scenario: The first note creates the project file

- **GIVEN** a workspace with no `LUNATE.md`
- **WHEN** `remember` is called with `builds with .NET 11`
- **THEN** the repository root's `LUNATE.md` contains a `# Project notes` heading and the note as a bullet, and the result says the file was created

#### Scenario: Appending keeps existing notes

- **GIVEN** a `LUNATE.md` whose bytes already end with a note and a newline
- **WHEN** `remember` is called with another note
- **THEN** the previous bytes are unchanged and the new bullet follows them

#### Scenario: A missing final newline is repaired without rewriting a line

- **GIVEN** a `LUNATE.md` that does not end with a line ending
- **WHEN** `remember` is called
- **THEN** one line ending is inserted after the existing text and the new bullet follows it

#### Scenario: The budget refuses an append and leaves the file unchanged

- **GIVEN** a `LUNATE.md` already at the 8,000-character budget
- **WHEN** `remember` is called with a note that would exceed it
- **THEN** the call is an error naming the current size, the budget and how to proceed, and the file's bytes are unchanged

#### Scenario: Invalid notes are refused without a write

- **GIVEN** a workspace with no `LUNATE.md`
- **WHEN** `remember` is called with an empty note, a multi-line note or an unknown argument
- **THEN** the call is an error and no file is created

#### Scenario: The tool has no global target

- **GIVEN** any workspace
- **WHEN** `remember` is called
- **THEN** it writes only the repository or worktree root's `LUNATE.md`, never a user-level file

### Requirement: Core web tools

`Lunate.Coding`'s core tool set SHALL include `web_search` and `web_fetch` beside `read`, `write`,
`edit`, `bash` and `todo`: every harness built by the factory for the interactive session or ACP registers both,
both SHALL declare `ToolRisk.Execute`, their schemas SHALL be hand-written JSON like every other tool,
and the run's tool filter SHALL select or drop them by name exactly as it does for `bash`. A print
(`-p`) run SHALL withhold both: a headless run has no person to approve an open-world call and no
network budget to justify it (`print-mode` owns that set). The optional
`tools.extra` list SHALL keep refusing a core name, now including the two web names, so an optional
entry can never shadow a web tool.

#### Scenario: The core set includes the web tools

- **GIVEN** a harness built without optional tools for an interactive session or ACP
- **WHEN** its registry is read
- **THEN** it holds `read`, `write`, `edit`, `bash`, `todo`, `web_search` and `web_fetch`, in that
  order, and both web tools declare `Execute` risk

#### Scenario: The tool filter can drop a web tool

- **GIVEN** a core registry and a run whose tool selection is `read` and `web_fetch`
- **WHEN** the filter is applied
- **THEN** only those two tools remain

#### Scenario: An optional entry cannot name a web tool

- **GIVEN** `tools.extra` set to `["web_search"]`
- **WHEN** the settings are validated or the harness is built
- **THEN** the entry is refused as a core tool name and no duplicate is registered

#### Scenario: A print run has no web tools

- **GIVEN** a print run built from the same workspace and settings as an interactive session
- **WHEN** each registry is read
- **THEN** the print run holds neither `web_search` nor `web_fetch` and the interactive session holds both

### Requirement: Background bash jobs

The bash tool family SHALL provide one per-session job registry shared by `bash`, `bash_output` and `bash_kill`. A background `bash` call SHALL allocate an id unique within the session, start the command with the foreground path's shell resolution, workspace root, guard, environment, UTF-8 decoding and detached process isolation, and return that id immediately. Job state SHALL NOT be written to the session file and SHALL NOT survive the session.

`bash_output` SHALL take a required `job_id` and return the combined stdout and stderr captured since the previous read of that job, followed by the job's state: still running, or ended with its exit code (culture-invariant). Output SHALL be the job's unread output, not its whole history. It SHALL be marked read-only. An ended non-zero exit SHALL be an error result carrying the exit code. A timed-out job SHALL report the same timeout wording as the foreground tool. An unknown id SHALL be an error naming the id and how to start a background job.

`bash_kill` SHALL take a required `job_id`, terminate that job's whole process tree children before parents with the same mechanism as the foreground path, reap it, and report that the tree was stopped. Killing an already-ended job SHALL report its exit code instead of failing. An unknown id SHALL be an error naming the id and how to start a background job. It SHALL be marked `Execute` risk so the approval policy covers ending processes.

Each captured stream SHALL stay bounded regardless of how much a job writes while unread: when unread output exceeds the capture cap, the oldest output SHALL be discarded, an explicit truncation marker SHALL appear once in the next `bash_output` result, and memory SHALL stay bounded. A background job SHALL use the same timeout as the foreground tool; on expiry it SHALL be killed and its next `bash_output` SHALL report the timeout. Ending a session SHALL kill every job it owns and wait for the kills, so no orphan survives.

#### Scenario: A job starts, is polled and ends with its exit code
- **GIVEN** a background job that prints a line and exits with code 7
- **WHEN** `bash_output` is called after it ends
- **THEN** the result contains the line and `exit code: 7`, and it is an error result

#### Scenario: Polling returns only unread output
- **GIVEN** a background job that prints `first`, waits, then prints `second`
- **WHEN** `bash_output` is called once after `first` and again after the job ends
- **THEN** the first result contains `first` and not `second`, and the second contains `second` and not `first`

#### Scenario: Killing stops the whole tree
- **GIVEN** a background job whose child writes a pid file and sleeps
- **WHEN** `bash_kill` names the job
- **THEN** the job is no longer running and both the command and the child it recorded are gone

#### Scenario: Unread output stays bounded
- **GIVEN** a background job that writes more than the capture cap before the first poll
- **WHEN** `bash_output` reads it
- **THEN** the result carries the truncation marker and the captured text stays within the cap

#### Scenario: The timeout still applies
- **GIVEN** a background job that outlives the tool's timeout
- **WHEN** the timeout expires and the job is polled
- **THEN** the result reports the timeout and the whole process tree is gone

#### Scenario: Session end leaves no job running
- **GIVEN** a session with a running background job
- **WHEN** the session ends
- **THEN** every job is killed and its process tree is gone before the session finishes

#### Scenario: Unknown jobs are teaching errors
- **GIVEN** no job with the requested id
- **WHEN** `bash_output` or `bash_kill` is called
- **THEN** the error names the id and says to start a background job with `bash` and `background: true`

### Requirement: Image generation tool

`generate_image` SHALL be registered beside the core tools whenever an image-generation profile
resolves through `usages.image`. Without such a profile the tool SHALL NOT be registered, so the
model is never offered a tool that cannot run. An unset `usages.image` SHALL register nothing and
print no notice; a configured profile that cannot serve the usage SHALL register nothing and warn
once naming the profile and `usages.image`. The tool SHALL take a required non-empty `prompt` string
and an optional workspace `path` string, and it SHALL make one image-generation call through the
resolved profile's client.

A successful call SHALL hand the returned bytes to the loop's existing tool-image path, so the
session sidecar stores them content-addressed (ADR-0018) and the transcript records one typed
`image` part. The model-facing result text SHALL start with the exact `[image <width>x<height>]`
placeholder and SHALL NOT contain image bytes; the placeholder's numbers SHALL be culture-invariant.
A successful call with a `path` SHALL additionally write the same bytes into the workspace and its
result SHALL name the relative path it wrote.

The returned bytes SHALL be accepted only when their magic bytes identify PNG, JPEG, GIF or WebP and
they stay within the image limits of 5 MB and 4096 pixels on either side. A refusal SHALL name the
actual value, the limit and the next step, in the same words the image input path uses.

With a `path`, the tool SHALL resolve it under the write tool's path rules: a relative path resolves
against the workspace, an absolute path inside the workspace is allowed, and a path outside it is
refused naming the requested path, the resolved target and the allowed roots before any generation
call is made. A directory target SHALL be refused, missing parent directories SHALL be created, and
an existing file SHALL be replaced. The write SHALL notify the run's file-change sink and SHALL be
covered by the write risk, so it needs the same approval a `write` call needs. A failed workspace
write SHALL be reported as an error naming the path and the reason; the generated image SHALL remain
attached to the conversation rather than silently dropped.

A provider failure SHALL be an error result naming the prompt, the profile name, the resolved model
id and the next step, and SHALL attach no image. The generation call's usage SHALL be charged to the
run as usage `image` with its profile, provider and resolved model id.

#### Scenario: A generated image is attached and stored

- **GIVEN** a stub generator returning a 640×480 PNG and an active session
- **WHEN** `generate_image` runs with a prompt and no path
- **THEN** the result text is `[image 640x480]`, the session message carries one typed image part
  whose digest is the SHA-256 of the returned bytes, and that digest names the session sidecar blob

#### Scenario: No usage means no tool and no notice

- **GIVEN** no `usages.image` key
- **WHEN** the harness is built
- **THEN** `generate_image` is not registered and no notice is printed

#### Scenario: An unusable image profile warns once

- **GIVEN** `usages.image` naming a profile that cannot serve image output
- **WHEN** the harness is built
- **THEN** `generate_image` is not registered and one warning names the profile and `usages.image`

#### Scenario: A path saves the bytes in the workspace

- **GIVEN** a resolved image profile and `path: "images/hero.png"`
- **WHEN** the approved call succeeds
- **THEN** `images/hero.png` exists with the returned bytes, the result names that relative path, and
  the run's file-change sink reports one created file

#### Scenario: A path outside the workspace is refused before generating

- **GIVEN** a `path` that resolves outside the workspace
- **WHEN** `generate_image` is called
- **THEN** it is refused naming the requested path, the resolved target and the allowed roots, and no
  image-generation call is made

#### Scenario: The workspace write needs the write risk's approval

- **GIVEN** the `ask` approval policy
- **WHEN** `generate_image` is offered for approval
- **THEN** it is declined exactly as `write` is, and `auto-edit` allows it

#### Scenario: A provider failure names the profile and model

- **GIVEN** a stub generator that fails
- **WHEN** `generate_image` runs
- **THEN** the result is an error naming the profile, the resolved model id and the next step, and it
  carries no image

#### Scenario: Bytes outside the image limits are refused

- **GIVEN** a stub generator returning 6 MB of PNG bytes
- **WHEN** `generate_image` runs
- **THEN** the error names `6.0 MB`, `5.0 MB` and the next step, and no image part is attached

### Requirement: The spill outcome is one exclusive case

A best-effort spill write SHALL produce exactly one outcome: `Spilled(path)`, `TooLarge` or
`Failed(error)`. The caller SHALL NOT be able to observe a spill pointer together with a failure or
with the too-large marker. A failure SHALL emit the failure notice and bound the result with the
count-only marker, and a too-large result SHALL emit no failure notice.

#### Scenario: A failed write reports the failure and no pointer

- **GIVEN** a spill directory that cannot be created
- **WHEN** a tool result over the limit is admitted
- **THEN** the failure notice is emitted once and the model receives the count-only marker

#### Scenario: A pointer and a failure never arrive together

- **GIVEN** any spill outcome
- **WHEN** a caller matches it
- **THEN** it carries a path, a too-large marker or an error, never two of them
