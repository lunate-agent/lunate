# agent-sessions Specification

## Purpose
The session file: an append-only JSONL of conversation entries that makes runs durable and resumable, with a byte-for-byte format guard against Microsoft.Extensions.AI serialization drift.

## Requirements

### Requirement: Session file format

A session file SHALL be append-only JSONL: a header line (schema, session `id`, `cwd`, `created`, `meai` informational version and — schema 2 — optional `repo` and `worktree` fields; schema 3 adds optional `origin` (`{sessionId, entryId}`) and optional `branched: true`) followed by one entry per line, each with `id`, `parentId`, `type` and a UTC timestamp. Message entries SHALL embed the `ChatMessage` exactly as `AIJsonUtilities` serializes it; assistant entries SHALL carry the resolved model id and usage when known. Schema 4 assistant usage metadata SHALL identify the usage (`chat`, `fast`, `decision`, `subagents`, or `compaction`), profile name, provider name and provider kind, and resolved model id; a decision usage SHALL additionally carry decision method (`native` or `adapter`) and probability. A loaded message whose content cannot be re-serialized byte-identically SHALL be preserved as its original raw JSON. Entry types SHALL continue to cover messages, compaction (`summary`, `replaces`), model changes (`model`), active-tool changes (`tools`), prompt-section changes (`section`, `text`), child-session links (`childSessionId`, `runId`), bounded nested-call records (`callId` and `calls` — name, capped arguments, status and duration in milliseconds only, never results; at most 32 calls per entry, arguments truncated at 200 characters), extension entries, active-leaf moves (`activeLeaf`, `leafId`) and branch summaries (`branchSummary`, `fromLeafId`, `summary`). The active leaf SHALL be the most recently appended entry, unless a later `activeLeaf` entry points elsewhere. The current schema SHALL be 4; the loader SHALL accept schema 1 (v1 semantics: no `repo`/`worktree`, no schema-2 entry kinds), schema 2, schema 3, and schema 4. Schema 3 image parts SHALL remain serialized as `{"$type":"image","digest":"<sha256>","mime":"image/png|image/jpeg|image/gif|image/webp","width":<int>,"height":<int>}` with bytes in the image blob store. Schema 4 SHALL add usage attribution without changing the embedded `ChatMessage` representation. A reader SHALL preserve and round-trip schema 1–3 data unchanged; a reader that encounters a schema newer than it supports SHALL refuse at the header with “created by a newer Lunate, please update,” not a parse error or silent misread. Unknown content discriminators SHALL also fail actionably. No schema SHALL contain provider configuration, a credential reference or a secret.

#### Scenario: A golden session file round-trips byte for byte

- **GIVEN** an existing golden file under `tests/fixtures/sessions/`
- **WHEN** it is deserialized and re-serialized
- **THEN** the bytes are identical

#### Scenario: Entry chains are explicit

- **GIVEN** an appended entry
- **WHEN** it is serialized
- **THEN** it carries its own id, the previous entry's id as `parentId` and a UTC timestamp

#### Scenario: A schema 1 file loads unchanged

- **GIVEN** a schema 1 session file
- **WHEN** it is loaded
- **THEN** it loads with null `repo`/`worktree` and v1 entry semantics

#### Scenario: A schema 2 file loads unchanged

- **GIVEN** a schema 2 session file
- **WHEN** it is loaded and re-serialized
- **THEN** its bytes are unchanged

#### Scenario: A schema 3 file round-trips cache lanes

- **GIVEN** a schema 3 session whose usage carries positive cache-read and cache-write counts
- **WHEN** it is loaded and re-serialized
- **THEN** `input`, `output`, `cacheRead` and `cacheWrite` are byte-identical

#### Scenario: A zero cache count is omitted

- **GIVEN** a usage record whose provider reported no cache tokens
- **WHEN** the message entry is written
- **THEN** the usage object has no `cacheRead` or `cacheWrite` field

#### Scenario: A schema 3 image part round-trips

- **GIVEN** a schema 3 message carrying an image reference
- **WHEN** it is loaded and re-serialized
- **THEN** the `$type`, digest, mime, width and height are byte-identical

#### Scenario: Unknown parts still fail

- **GIVEN** a schema 4 message with an unrecognized `$type`
- **WHEN** it is loaded
- **THEN** loading fails naming the file and line

#### Scenario: Nested-call records are bounded

- **GIVEN** a tool call with more than 32 nested calls or arguments beyond 200 characters
- **WHEN** the nested-call record is appended
- **THEN** arguments are truncated with a marker and at most 32 calls are recorded, never results

#### Scenario: A routed response records its backend

- **GIVEN** a response produced through a virtual model
- **WHEN** the session entry is appended
- **THEN** it carries the resolved backend's model id, not the virtual model id

#### Scenario: Usage attribution round-trips in schema 4

- **GIVEN** schema 4 assistant usage for `fast` from provider `local-a` and model `local-a/model-x`
- **WHEN** the session is loaded and re-serialized
- **THEN** usage, provider, resolved model id, and token lanes are byte-identical

Schema 4 usage attribution SHALL identify usage, profile name, provider name and provider kind, and resolved model id. Decision provenance SHALL additionally carry decision method (`native` or `adapter`) and probability. Session attribution SHALL NOT contain endpoints, headers, credential references, capabilities or secrets.

#### Scenario: Decision provenance records method and probability

- **GIVEN** a schema 4 decision usage from an adapter model
- **WHEN** the decision record is written
- **THEN** it carries decision method `adapter`, probability, profile name, provider name and kind, and resolved model id, with no provider configuration, credential reference or value

#### Scenario: Legacy sessions do not invent attribution

- **GIVEN** a schema 1, 2, or 3 session without usage/provider fields
- **WHEN** a schema 4 reader loads it
- **THEN** it loads with attribution absent rather than inferring a usage or provider

#### Scenario: Schema 4 golden is added without rewriting old fixtures

- **GIVEN** existing schema 1–3 golden fixtures and a new schema 4 fixture
- **WHEN** the format guard runs
- **THEN** every existing fixture remains byte-identical and the schema 4 fixture round-trips exactly

### Requirement: Session store and resume

`Session` SHALL create a file (writing the header with the optional repository identity and worktree), append entries with store-assigned ids and parent chain (`AppendMessage`, `AppendCompaction`, `AppendModelChange`, `AppendActiveTools`, `AppendPromptSection`, `AppendChildSession`, `AppendNestedCalls`, `AppendExtension`), load a file validating the header schema — accepting schema 1, 2 and 3, failing with an actionable error naming the schema and the file for anything newer — and reconstruct the message history for resume via `ToHistory()`. A child session started by the subagent runner SHALL be a session file beside its parent's (same sessions directory) with a fresh id, and its header SHALL record the repository identity and worktree of the workspace the child actually runs in — the child's own root when the spawn named one, the parent's fields otherwise — and the parent SHALL carry the `AppendChildSession(childSessionId, runId)` link before the child run starts; resuming the parent SHALL surface the link and resuming the child SHALL load the child's own history. A parent session with linked child sessions SHALL replay deterministically: repeated loads reconstruct the same messages and links, and the rendered link lines are stable.

The store SHALL also serve launch-time session selection. `--continue` SHALL resolve the most recently modified session whose header `cwd` equals the current working directory, compared with the platform's path comparison (ordinal on Linux, ordinal-ignore-case elsewhere) against the canonicalized working directory, walking the whole sessions root so a moved worktree still resolves; with no match it SHALL fail with a message naming the working directory. `--resume` SHALL open the interactive session picker and SHALL be refused in print mode with a message naming `--session` and `--continue`. `--session <id|path>` SHALL load that session — an id resolves to `<id>.jsonl` across the store, a value containing a path separator or the `.jsonl` suffix is a path — and a missing or ambiguous value SHALL fail naming it. `--no-session` SHALL keep the run in memory without writing a file. The selection flags SHALL be mutually exclusive with each other and with `--no-session`; the CLI SHALL report the conflict as a usage error naming both flags. In ACP mode the editor owns session creation and loading, so the selection flags SHALL be usage errors there.

A session MAY carry a title. `/name <title>` SHALL write it beside the session file in a sidecar named `<sessionId>.title` (one UTF-8 line, trimmed, interior whitespace collapsed, at most 120 characters), atomically and without touching the append-only JSONL; an empty or over-long title SHALL be refused with a notice. Bare `/name` SHALL report the title or `(none)`. The session picker SHALL label a titled session `<title> — <id>` and SHALL keep the listing's ordering, bound and corrupt-file handling unchanged; a missing sidecar means the session has no title, never an error.

`/session` SHALL report the current session without a model call: the file path, the id, the message count and the accumulated input/output/cache-read/cache-write tokens reconstructed from the session's recorded usages (so the totals survive a resume). It SHALL print a cost line only when every recorded message names a model the catalog knows and every positive token lane has a known price; otherwise it SHALL print tokens only and never a zero cost. A schema 1 or 2 session SHALL print no cost when its model has a cache rate, because its input count includes cache tokens whose split was not recorded. The cost line SHALL show the session total and a split by model and by token lane (input, output, cache read, cache write), formatted culture-invariantly.

`--system-prompt <text>` SHALL replace the composed system prompt wholesale for the run — including the template's tool-call conventions, which the caller then owns — and `--append-system-prompt <text>` SHALL append the text after the composed prompt as its own section. Both SHALL be recorded in the session as prompt sections (`system` and `system-append`), so resuming replays them; an explicit CLI directive SHALL win over the recorded one, and no directive SHALL leave composition unchanged. CLI values SHALL take precedence over the resolved settings (environment included), which take precedence over defaults, in every mode where the flag applies.

#### Scenario: Append and load round-trip
- **GIVEN** a session with appended messages
- **WHEN** it is loaded again
- **THEN** the entries and the reconstructed history match what was appended

#### Scenario: Schema mismatch fails actionably
- **GIVEN** a session file whose header schema is unknown
- **WHEN** it is loaded
- **THEN** loading fails with an error naming the schema and the file

#### Scenario: Resume reconstructs the conversation
- **GIVEN** a loaded session
- **WHEN** its history is reconstructed
- **THEN** the messages appear in append order, ready to seed a harness

#### Scenario: Child sessions link before the child runs
- **GIVEN** a subagent child run started from a parent with a session
- **WHEN** the child session file and the parent link are inspected
- **THEN** the child file sits beside the parent's with its own id, and the parent's child-session link (appended before the child started) names the child's session id and run id

#### Scenario: Linked sessions replay deterministically
- **GIVEN** a parent session with child-session links and the linked child files
- **WHEN** the files are loaded and rendered repeatedly
- **THEN** the reconstructed messages, the links and the rendered link lines are identical every time

#### Scenario: A worktree child's header records its own worktree
- **GIVEN** a subagent spawn naming a workspace root in another worktree of the same repository
- **WHEN** the child session file is inspected
- **THEN** it sits beside the parent's and its header records the child root's repository identity and worktree path, distinct from the parent's worktree field

#### Scenario: Continue picks the newest session for the working directory

- **GIVEN** several sessions whose headers record the current working directory
- **WHEN** `lunate --continue` starts
- **THEN** the most recently modified of them loads and the conversation continues from its history

#### Scenario: Continue never crosses working directories

- **GIVEN** a newer session recorded for another working directory
- **WHEN** `--continue` resolves the current directory
- **THEN** that session is ignored, and with no session for the directory the command fails naming the directory

#### Scenario: Resume is refused in print mode

- **GIVEN** print mode
- **WHEN** `lunate -p --resume "hi"` runs
- **THEN** it exits non-zero without a model call, and the message names `--session` and `--continue`

#### Scenario: A specific session loads by id or path

- **GIVEN** a session id and a session file path
- **WHEN** `--session <id>` and `--session <path>` start
- **THEN** both load that file and its history seeds the run

#### Scenario: No-session writes nothing

- **GIVEN** an empty sessions directory
- **WHEN** a run starts with `--no-session`
- **THEN** the conversation works and the directory stays empty

#### Scenario: Selection flags conflict as a usage error

- **GIVEN** two selection flags, or a selection flag with `--no-session`
- **WHEN** the CLI parses the invocation
- **THEN** it exits with a usage error naming both flags and starts no session

#### Scenario: Name sets the title and the picker shows it

- **GIVEN** an idle session
- **WHEN** `/name Refactor the parser` is submitted and the session picker opens
- **THEN** the title is stored in the sidecar, the JSONL is unchanged, and the row reads `Refactor the parser — <id>`

#### Scenario: Session reports path, id, count and tokens without a price

- **GIVEN** a session whose model has no catalog pricing
- **WHEN** `/session` is submitted
- **THEN** it prints the path, id, message count and input/output tokens, and no cost line

#### Scenario: Session reports a priced total with splits

- **GIVEN** a session whose recorded messages all name priced models, with cache lanes
- **WHEN** `/session` is submitted
- **THEN** it prints the tokens, the total cost, the per-model split and the input/output/cache-read/cache-write split

#### Scenario: One unpriced model suppresses the total

- **GIVEN** a session with two models, one priced and one without pricing
- **WHEN** `/session` is submitted
- **THEN** it prints tokens only and no cost line, never `$0`

#### Scenario: An old session with cache pricing stays token-only

- **GIVEN** a schema 2 session whose model has a cache-read rate and no recorded cache counts
- **WHEN** `/session` is submitted
- **THEN** it prints tokens only, because the cache split is unknown

#### Scenario: Directives survive a resume

- **GIVEN** a session started with `--system-prompt` and `--append-system-prompt`
- **WHEN** it is resumed without those flags
- **THEN** the recorded sections compose the prompt identically, and an explicit CLI directive replaces the recorded one

### Requirement: Format guard
The golden files SHALL be verified byte for byte in the test suite; when a Microsoft.Extensions.AI update changes serialization, the schema SHALL be bumped and a migration added, recorded in an ADR — goldens SHALL NOT be edited silently to match new output. Schema 3 SHALL add a new image golden; every schema 1 and schema 2 golden SHALL keep its exact bytes as a load-compatibility golden.

#### Scenario: Serialization drift fails the guard
- **GIVEN** a Microsoft.Extensions.AI update that changes the embedded message output
- **WHEN** the golden test runs
- **THEN** it fails, pointing at the changed golden

#### Scenario: The schema 3 image golden is added

- **GIVEN** the schema 3 golden carrying an image reference
- **WHEN** the golden test runs
- **THEN** it round-trips byte for byte, and every schema 1 and schema 2 golden still does

### Requirement: Session location
`SessionPaths` SHALL place sessions under `~/.lunate/sessions/`, one JSONL file per session named `<sessionId>.jsonl`. Inside a repository, sessions SHALL group by repository identity with one folder per worktree: `<hash8(repoIdentity)>/<hash8(worktreePath)>/`; outside a repository, sessions SHALL group by working directory: `<hash8(cwd)>/`. Each hash SHALL be the first eight lowercase hexadecimal characters of the SHA-256 of the respective string.

#### Scenario: Location is stable per project
- **GIVEN** the same working directory
- **WHEN** the sessions directory is resolved twice
- **THEN** both resolutions are identical, and different directories hash differently

#### Scenario: Grouping separates worktrees of one repository
- **GIVEN** two worktrees of one repository
- **WHEN** their session directories are resolved
- **THEN** both live under the same repository folder and each has its own worktree folder

### Requirement: Extension entries and unknown content
Extension entries SHALL use the namespaced type `ext/<extension-id>/<type>` with the standard envelope and an opaque JSON payload. The payload SHALL be preserved as raw JSON text and re-emitted byte for byte when the session is rewritten. Content the core can deserialize but not re-serialize byte-identically (for example provider-hosted tool results) SHALL be preserved in message entries the same way. Content with an unrecognized `$type` discriminator SHALL fail on load with an error naming the file and the line.

#### Scenario: Extension payloads survive a rewrite byte for byte

- **GIVEN** a session with an extension entry whose payload contains interior whitespace or ordering the writer chose
- **WHEN** it is loaded and re-serialized
- **THEN** the payload bytes are identical

#### Scenario: Unknown content survives a rewrite

- **GIVEN** a message entry containing a content kind the core can deserialize but cannot re-serialize byte-identically
- **WHEN** it is loaded and re-serialized
- **THEN** the original content bytes are preserved

#### Scenario: Unrecognized content fails actionably

- **GIVEN** a message entry with an unrecognized `$type` discriminator
- **WHEN** it is loaded
- **THEN** loading fails with an error naming the file and the line

### Requirement: Session listing

The store SHALL list a session directory for the picker: one entry per `.jsonl` file — session id, created (from the header) and last modified — ordered newest first by last-modified, then by creation time, then by session id, the creation time and id tie-breaks both descending, bounded to the most recent 20, skipping files whose header cannot be read. Listing SHALL NOT modify or rewrite any file.

#### Scenario: Newest first with a bound

- **GIVEN** more session files than the cap in a directory
- **WHEN** the directory is listed
- **THEN** at most 20 entries return, newest first, with unique ids

#### Scenario: Equal modification times order deterministically

- **GIVEN** session files sharing a modification time (for example two sessions created in the same second)
- **WHEN** the directory is listed
- **THEN** the order is deterministic: newest creation time first, then the id descending

#### Scenario: A corrupt file is skipped

- **GIVEN** a `.jsonl` whose header is unreadable
- **WHEN** the directory is listed
- **THEN** the file is skipped and the rest still list

### Requirement: Image blob store

A session SHALL store image bytes outside its JSONL, in a per-session directory beside the session file: `<sessions-dir>/<session-id>/images/<sha256>.<ext>` where `<ext>` is `png`, `jpg`, `gif` or `webp` from the sniffed media type and `<sha256>` is the lowercase hexadecimal SHA-256 of the bytes. Writes SHALL be content-addressed and deduplicated within the session: storing identical bytes twice SHALL leave one file. A write SHALL go to a temporary file in the same directory and then rename atomically; a failed write SHALL leave no partial blob. Only names matching `^[0-9a-f]{64}\.(png|jpg|gif|webp)$` SHALL be treated as blobs. A run without a session SHALL keep images in memory and write nothing.

A session open SHALL sweep its own image directory: after a successful load it SHALL collect every digest referenced by a message entry — typed image parts and raw-preserved message JSON alike — and delete only blob-named files whose digest is unreferenced, plus temporary files older than one day. The sweep SHALL never delete a referenced blob, never touch a directory outside the session's own image directory, and SHALL NOT run for a listing. Compaction SHALL NOT delete blobs: the full history keeps its entries even when the request no longer sends them.

The harness SHALL validate that every referenced blob exists before a resumed run starts and SHALL fail with an error naming the digest and the missing file; it SHALL NOT send a request with a silently missing image.

#### Scenario: Identical bytes are stored once

- **GIVEN** two attachments with identical PNG bytes in one session
- **WHEN** both are stored
- **THEN** the image directory contains one file named by the digest

#### Scenario: The sweep keeps referenced blobs

- **GIVEN** a loaded session whose entries reference digest A and an image directory holding A and B
- **WHEN** the session opens
- **THEN** A remains and B is removed

#### Scenario: The sweep understands raw-preserved messages

- **GIVEN** a message entry preserved as raw JSON that references digest A
- **WHEN** the session opens
- **THEN** A remains

#### Scenario: Compaction keeps the blobs

- **GIVEN** a session compacted so an old image turn is summarized
- **WHEN** the session is opened again
- **THEN** the blob referenced by the original message entry is still present

#### Scenario: A missing blob fails before the run

- **GIVEN** a session entry referencing a digest whose file was removed
- **WHEN** the run starts
- **THEN** it fails with an error naming the digest and the expected path, and no request is sent

#### Scenario: No-session writes nothing

- **GIVEN** a run started with `--no-session` and an image
- **WHEN** the run completes
- **THEN** the sessions directory contains no image directory

### Requirement: Listing never reads blobs

`Session.List` SHALL list sessions from their header lines only and SHALL NOT read, stat or sweep any image directory. An unreadable or very large image store SHALL NOT change the listing's ordering, bound or contents.

#### Scenario: Listing ignores the image store

- **GIVEN** a sessions directory holding a session with a large image directory
- **WHEN** the directory is listed
- **THEN** the listing returns the session and reads only its header line

### Requirement: Active path and per-path compaction

The model SHALL see exactly the entries on the active leaf's `parentId` chain, root to leaf. A compaction entry SHALL apply only when the compaction entry itself is on that chain; entry ids in its `replaces` list that are not on the chain SHALL be ignored rather than treated as missing. Request digests for a session with a single path SHALL be computed exactly as they are today, so the existing goldens pin the behaviour.

Switching the leaf SHALL append a `SessionActiveLeafEntry` naming the new leaf; the session's file SHALL NOT be rewritten. A leaf that points at an unknown entry id SHALL be refused at load with an actionable error naming the file and the id.

#### Scenario: Only the active path reaches the model

- **GIVEN** a session whose entries branch at one message
- **WHEN** the active leaf points down the second branch
- **THEN** the request carries only the entries on that branch's chain, root to leaf

#### Scenario: A compaction on a dead branch does not apply

- **GIVEN** a compaction entry on a branch that is not the active path
- **WHEN** the request is built
- **THEN** the compaction is ignored and the live entries on the active path are sent

#### Scenario: A single-path session keeps its digest

- **GIVEN** a session with no `activeLeaf` entry
- **WHEN** its request digest is computed
- **THEN** it equals the digest the current release computes for the same entries

#### Scenario: An unknown leaf id is refused

- **GIVEN** an `activeLeaf` entry naming an id the file does not contain
- **WHEN** the session is loaded
- **THEN** loading fails naming the file and the id

### Requirement: Branch summary on leave

When a branch switch is requested with the summary option enabled, the summariser SHALL make exactly one model call on the session's active model and SHALL write a `SessionBranchSummaryEntry` as the **first entry after the leaf being moved to**, with `parentId` equal to that leaf, `fromLeafId` naming the abandoned tip and `summary` the produced text. The entry SHALL NOT be a compaction and SHALL carry no `replaces` list. The prompt before confirming SHALL show the estimated input tokens and state that one model call will be made; the call's usage SHALL be recorded in the session's normal accounting. Without the option the switch SHALL write only the `activeLeaf` entry and SHALL NOT ask for confirmation: the abandoned branch stays reachable through `/tree`, and the notice after the move SHALL say so. The summary option's prompt SHALL name the model that will make the call and give an estimate of the call's cost.

#### Scenario: The summary sits on the path the model sees

- **GIVEN** a switch from branch A to branch B with the summary enabled
- **WHEN** the summary is written
- **THEN** its `parentId` is B's leaf, it is the next entry on B's path, and it is absent from A's path

#### Scenario: A summary is not a compaction

- **GIVEN** a written branch summary
- **WHEN** the request for the new path is built
- **THEN** the summary is ordinary context and no `replaces` list exists for it

#### Scenario: Disabled means no call

- **GIVEN** a switch with the summary option off
- **WHEN** it completes
- **THEN** no model call is made and only the `activeLeaf` entry is appended

### Requirement: Fork and clone provenance

`/fork` SHALL write a new session file containing the picked entry's own chain — root to that entry, whether or not it lies on the active path — with `schema: 3` and an `origin` header naming the source session and that entry. `/clone` SHALL write a new session file containing every entry of the source session, with the same `origin`, whose `entryId` SHALL be the source session's active leaf at the moment of cloning. Neither SHALL copy the follow-up queue, and a fork whose picked point is not a message boundary while a run is active SHALL be refused before any file is written.

#### Scenario: A fork starts at the picked entry

- **GIVEN** a session with ten entries
- **WHEN** `/fork` picks the fourth
- **THEN** the new file has a header carrying `origin` and exactly the entries up to and including the fourth

#### Scenario: A clone copies everything

- **GIVEN** a session with a branch that is not active
- **WHEN** `/clone` runs
- **THEN** the new file contains every entry of the source file and the same `origin`

#### Scenario: A fork while running is refused

- **GIVEN** an active run
- **WHEN** `/fork` runs
- **THEN** the command reports that the turn is still running and no file is created

### Requirement: Question interactions remain paired in session messages

An `ask_user` request and its answer or unanswered outcome SHALL be preserved together in the assistant tool-call and tool-result messages already stored by the session. An MCP elicitation request and response SHALL be included as a labelled question/answer pair in its enclosing MCP tool result. Loading and replaying the session SHALL preserve interaction order and values without changing the session schema.

#### Scenario: A resumed session retains the question and answer

- **GIVEN** a session with an `ask_user` call and its answered tool result
- **WHEN** the session is loaded and its history is reconstructed
- **THEN** the assistant question call and matching answer result are both present in order with the original labels and text

#### Scenario: An unanswered request is also recorded as a pair

- **GIVEN** a session with an `ask_user` request that returns `unanswered: no user present`
- **WHEN** the session is loaded or exported
- **THEN** the question and its unanswered outcome remain paired and no schema migration is needed

#### Scenario: An MCP exchange is retained in its tool result

- **GIVEN** a session whose MCP tool call received a form elicitation from a server
- **WHEN** the tool result is recorded
- **THEN** it contains the server-labelled question and the user's response together in request order

### Requirement: Decision provenance in the session file
Decision metadata SHALL be persisted only through the schema-4 per-usage attribution contract approved in ADR-0027: for a `decision` usage the assistant usage metadata SHALL name the usage, profile name, provider name and kind, resolved model id, decision method (`native` or `adapter`) and probability. The session file SHALL NOT record the decision's option set, subject details, prompts to the decision model, provider configuration, credential references or secrets. A resumed session SHALL show recorded decision provenance as recorded, even if the profile or provider referenced by a historical decision later disappears from settings.

#### Scenario: A decision usage attribution round-trips on resume
- **GIVEN** a session whose schema-4 metadata records a `decision` usage with method `adapter` and probability 0.72
- **WHEN** the session is saved and resumed
- **THEN** the decision attribution is returned exactly as recorded, and the session shows no provider configuration or credential reference

#### Scenario: A profile deleted after a session keeps its provenance
- **GIVEN** a session with recorded decision provenance whose profile was later removed from settings
- **WHEN** the session is resumed
- **THEN** the historical attribution remains as recorded with a one-line notice naming the missing profile, and later decisions record the current resolution

### Requirement: Tool-output spill files

A session SHALL own the directory `<sessions-dir>/<session-id>/tool-output/`, beside its image blobs, holding the full text of tool results the loop admitted as a pointer. Files SHALL be named `<run>-<seq>.txt` from the run id and the call's deterministic sequence, SHALL be LF and UTF-8 without BOM on every platform, SHALL be owner-only (`0600`, directory `0700`) where the platform has file modes, and SHALL NOT exceed 64 MB. A write SHALL go to a temporary file in the same directory and move into place atomically; a failed write SHALL leave no partial file and SHALL NOT fail the tool. The session file SHALL store only the admitted text the model saw — the pointer, not the full transcript — and SHALL remain schema 3; the spill directory is auxiliary, never transcript state. A run without a session SHALL write no spill file. Loading a session SHALL leave its spill files in place, so a resumed run can read the path a marker names; the directory is not swept like the image store.

#### Scenario: A spilled result is session-owned

- **GIVEN** a session run whose tool result is over the spill threshold
- **WHEN** the files are inspected
- **THEN** the full text is under `<sessions-dir>/<session-id>/tool-output/<run>-<seq>.txt`, the directory is owner-only, and the session file stores only the pointer the model saw

#### Scenario: The bytes do not depend on the platform

- **GIVEN** a spill file written on Windows and the same result written on Linux
- **WHEN** the bytes are compared
- **THEN** both are LF and UTF-8 without BOM and are identical for identical text

#### Scenario: A resumed run can still read the file

- **GIVEN** a session with a spilled result
- **WHEN** the session is loaded again and the marker's path is read
- **THEN** the file is still there and its content is the full masked text

#### Scenario: No session writes nothing

- **GIVEN** a `--no-session` run whose result is over the spill threshold
- **WHEN** the run completes
- **THEN** the sessions directory contains no `tool-output` directory for it

#### Scenario: A failed write leaves no partial file

- **GIVEN** a spill write that fails
- **WHEN** the directory is inspected
- **THEN** no temporary or partial file remains and the tool result was still delivered

### Requirement: Context accounting

The session SHALL record the provider's reported usage for each assistant message against the request as it was actually sent — after masking, `FullOutput` projection, spill pointers and stale-read notices. It SHALL NOT record an estimate of its own, and `/session` and the footer totals SHALL keep their current shape: the recorded input, output, cache-read and cache-write lanes. A tool result that admitted a pointer SHALL therefore show a smaller input count than the same result admitted in full, and the difference SHALL be attributable without hand-written character counts.

#### Scenario: A pointer costs fewer recorded input tokens

- **GIVEN** the same tool result admitted once in full and once as a pointer
- **WHEN** the two assistant entries are compared
- **THEN** the pointer entry records fewer input tokens, and the difference equals the provider's count for each request as sent

#### Scenario: The session never stores an estimate

- **GIVEN** a run whose request is estimated at 12,000 tokens
- **WHEN** the provider reports 11,240 input tokens
- **THEN** the session entry records 11,240, not 12,000

#### Scenario: A stale notice reduces the next request

- **GIVEN** a read result that a later mutation superseded
- **WHEN** the next assistant entry is recorded
- **THEN** its input count is smaller than the request that carried the full read, and the session still holds the original read entry

### Requirement: Run-limit records and resumed spend

A sessioned run that ends because it reached its cost or wall-clock limit SHALL append one
extension entry to the session before the run's terminal event. The entry SHALL name the limit
(`cost` or `time`), its configured value and the spend or elapsed time reached, with invariant
number formatting. The entry SHALL use the namespaced `ext/lunate/run-limit` type and SHALL NOT
change the session schema.

When a harness is built over a loaded session, it SHALL seed its cost accumulator from every
recorded message and model-usage usage in that session: a provider-reported `cost` is used as
recorded, otherwise the catalog prices the record's model and token lanes. A record that cannot be
priced is not counted as zero. The seeded total is the spend a configured cost limit is checked
against, so a resumed session keeps the spend it had before the restart.

#### Scenario: A limit is recorded before the terminal event

- **GIVEN** a sessioned run that reaches its cost limit
- **WHEN** the session entries are read
- **THEN** one `ext/lunate/run-limit` entry names `cost`, the limit and the spend, and it precedes the run's terminal event

#### Scenario: A resumed session keeps its spend

- **GIVEN** a session whose recorded usages price to a known total
- **WHEN** a harness resumes it with a cost limit equal to that total
- **THEN** the resumed run ends with `cost_limit` before a model request, and the event's spend equals the recorded total

#### Scenario: Unpriced history is not zero spend

- **GIVEN** a session whose recorded usage names a model with no catalog price
- **WHEN** the harness seeds its spend
- **THEN** that record contributes no priced amount rather than a synthetic zero

### Requirement: A caller-chosen session id

The store SHALL serve a caller-chosen session id for the frontends. `--session-id <id>` SHALL
resolve `<id>.jsonl` inside the working directory's own session directory — the same directory a
fresh run writes to — and SHALL load it when it exists and create it when it does not, with the
repository identity and worktree of a fresh session recorded in its header. The value SHALL be an id,
never a path, and SHALL match the session id grammar: 1 to 128 characters from `A-Z`, `a-z`, `0-9`,
`.`, `_` and `-`, starting with a letter or digit and without `..`. A value outside that grammar
SHALL be a usage error naming the flag and the value, before any session is created. A same-named
session in another worktree's session directory SHALL be neither loaded nor overwritten.
`--session-id` SHALL join the session selection flags: mutually exclusive with `--session`,
`--continue`, `--resume` and `--no-session`, reported as a usage error naming both flags, and a
usage error in ACP mode where the editor owns session creation. Unlike `--session <id>`, the id is
not searched across the store, so it can never be ambiguous.

#### Scenario: Creating an id that does not exist

- **GIVEN** a working directory whose session directory has no `<id>.jsonl`
- **WHEN** a run starts with `--session-id <id>`
- **THEN** `<id>.jsonl` is created in that directory with `<id>` as its header id and the working
  directory and repository identity recorded

#### Scenario: Continuing an id that exists

- **GIVEN** `<id>.jsonl` in the working directory's session directory
- **WHEN** a run starts with `--session-id <id>`
- **THEN** that file loads and its history seeds the run, with no second file and no ambiguity error

#### Scenario: Another worktree's id is not reused

- **GIVEN** a same-named session in another worktree's session directory
- **WHEN** a run starts here with `--session-id <id>`
- **THEN** the other file is untouched and this working directory creates its own `<id>.jsonl`

#### Scenario: An invalid id creates nothing

- **GIVEN** `--session-id` with a value containing a path separator, `..`, a leading `.` or a
  character outside the grammar
- **WHEN** the invocation is parsed
- **THEN** it is a usage error naming the flag and the value, and no session file is written

#### Scenario: The caller-chosen id joins the selection conflicts

- **GIVEN** `--session-id` together with `--session`, `--continue`, `--resume` or `--no-session`,
  or with `--acp`
- **WHEN** the invocation is parsed
- **THEN** it is a usage error naming the flags and no session starts

### Requirement: Todo list replay from tool calls

The todo list SHALL live in the session's existing `todo` tool-call and tool-result messages, with no new session entry and no schema change. Loading a session SHALL reconstruct the current list from the last valid `todo` call on the active path, so a resumed session shows the same list before any new call. A later invalid call SHALL NOT replace the list a valid earlier call established, and a session with no valid `todo` call SHALL reconstruct no list. Replaying a session twice SHALL produce the same list, and the session file's bytes and golden fixtures SHALL be unchanged by the tool.

#### Scenario: Resume replays the last valid list

- **GIVEN** a session whose model called `todo` twice with valid lists
- **WHEN** it is loaded and resumed
- **THEN** the active path yields the second list, with every item and status identical to the recorded call

#### Scenario: An invalid later call does not replace the list

- **GIVEN** a session with a valid `todo` call followed by a refused one
- **WHEN** it is resumed
- **THEN** the valid list is the one reconstructed

#### Scenario: No todo call reconstructs nothing

- **GIVEN** a session that never called `todo`
- **WHEN** it is resumed
- **THEN** no todo list is reconstructed and the live area shows no plan

#### Scenario: The session format does not change

- **GIVEN** a session containing `todo` calls
- **WHEN** it is written and loaded again
- **THEN** its header schema is unchanged, no new entry type appears, and the committed golden session fixtures still pass

### Requirement: Session search

The store SHALL answer one read-only question over the whole sessions root: which past turns contain
a phrase. `lunate sessions search <query>` SHALL scan every `.jsonl` under the sessions root linearly,
in the store's own recursion (hidden and system files included, symlinked directories not followed),
and return one row per matching turn carrying the session id, the turn's timestamp, the header's
`cwd`, the surrounding message text and the session file path. Matching SHALL be a case-insensitive
ordinary substring test over the text of `user` and `assistant` message entries — never over tool
results, compaction summaries, extension entries or image blobs — and a query SHALL be used verbatim
(no regex, no token splitting). Session files SHALL be considered newest last write first, capped
before any line is read, with equal write times ordering by path so the choice is deterministic;
rows SHALL keep file order within one session.

The scan SHALL state and enforce its bound: at most 200 session files and 8 MiB of message text per
invocation, and at most 20 matches. It SHALL NOT build or keep an index, a cache or a second store.
When a bound stops the scan the result SHALL say so; the bound itself SHALL print with every search.

A malformed JSONL line SHALL be skipped and counted, never fatal: the file's other lines, and every
other file, SHALL still be searched. A file whose header line cannot be read SHALL be skipped like a
listing skips it. Searching SHALL NOT create, append to or rewrite any file; the image sweep and the
writer claim SHALL NOT run for a search.

`lunate sessions search` SHALL print each row's session id, timestamp, `cwd`, snippet and session
path to stdout, and with `--json` the same rows as a JSON array on stdout. The summary line that
states the bound and whether the scan stopped SHALL print with every search; with `--json` that
summary SHALL go to stderr so stdout stays one JSON array. It SHALL exit 0 with no match, printing
that nothing matched plus the bound, and exit 2 on a missing query or an unknown argument. A
timestamp SHALL be formatted culture-invariantly. The snippet SHALL be a single line: the message
text around the first match, whitespace collapsed, bounded with `…` when text was cut.

#### Scenario: A query returns the matching turn with its session facts

- **GIVEN** a session file whose user turn says "let us settle the retry budget"
- **WHEN** `lunate sessions search retry budget` runs over that sessions root
- **THEN** one row prints the session id, the turn's timestamp, the header's `cwd`, a snippet around
  "retry budget" and the session file path

#### Scenario: No match is an empty result

- **GIVEN** sessions whose turns do not contain the phrase
- **WHEN** the phrase is searched
- **THEN** no row prints, the output says nothing matched, the bound prints, and the exit code is 0

#### Scenario: A malformed line does not abort the search

- **GIVEN** a session file with a matching turn and one line that is not valid JSON
- **WHEN** the phrase is searched
- **THEN** the matching turn still returns and the result reports the skipped line

#### Scenario: The JSON form keeps stdout one array and states its bound

- **GIVEN** a search run with `--json`
- **WHEN** it completes
- **THEN** stdout parses as one JSON array of rows and stderr names the bound and whether the scan
  stopped there

#### Scenario: The bound is stated and enforced

- **GIVEN** a sessions root with more than 200 session files
- **WHEN** a search runs
- **THEN** at most 200 files and 20 matches are scanned and the output names the bound and that it
  stopped

#### Scenario: Only conversation turns match

- **GIVEN** a session whose tool result and compaction summary contain the phrase but whose user and
  assistant turns do not
- **WHEN** the phrase is searched
- **THEN** no row returns

#### Scenario: Searching writes nothing

- **GIVEN** a sessions root whose files have known bytes and modification times
- **WHEN** a search runs
- **THEN** every file keeps its bytes and modification time and no new file appears

### Requirement: Prompt-layer record

A print (`-p`) run SHALL record the prompt layers it composed on its session as one prompt-section
entry named `layers`: the layer names in composition order, one per line, the base first (`base`) and
the mode overlay after it (`print`) when the `printOverlay` settings row selected it. The entry SHALL
ride the existing prompt-section entry, so the session format and its schema stay unchanged, and it
SHALL be a record rather than instruction: a resumed run SHALL recompose from the current binary and
record the selection it now runs with — appending a new entry when that selection changed and
appending none when it did not — instead of replaying the recorded names. A replacement
`--system-prompt` directive SHALL own the whole prompt, so no layer composes and the run SHALL record
no `layers` entry (its existing `system` entry names the replacement); a `--append-system-prompt`
directive SHALL leave the layer record unchanged. A run with no session (`--no-session`) SHALL write
no record. An interactive or ACP run composes no mode layer and so writes no `layers` entry; its
entries are otherwise as they were, apart from the `prompt-class` entry a composing class layer
records, which is a separate entry and neither replaces this one nor is replaced by it.

#### Scenario: A print run with the row off records the base

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the run composes its prompt on a session
- **THEN** the session carries one `layers` prompt-section entry whose text is `base`

#### Scenario: A print run with the row on records the base and the layer

- **GIVEN** a print run with `printOverlay` on
- **WHEN** the run composes its prompt on a session
- **THEN** the session's `layers` entry carries `base` on its first line and `print` on the second,
  in composition order

#### Scenario: A resume records the selection it now runs with

- **GIVEN** a session started by a print run with the row off
- **WHEN** it is resumed with the row on
- **THEN** the resume appends a `layers` entry naming `base` and `print`, and a further run with the
  same selection appends no second entry

#### Scenario: A replacement directive leaves no layer record

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the run creates its session
- **THEN** the session carries the `system` entry with `<text>` and no `layers` entry

#### Scenario: No session writes no layer record

- **GIVEN** a print run with `--no-session`
- **WHEN** the run composes its prompt
- **THEN** no session file is written, so no layer record is written

#### Scenario: A class layer leaves the mode record beside it

- **GIVEN** a print run with `printOverlay` on and a profile naming `small`
- **WHEN** the run composes and records its prompt on a session
- **THEN** the session carries a `layers` entry naming `base` and `print`, and a separate
  `prompt-class` entry reading `small (chosen)`

### Requirement: The prompt layers a session ran with

A session SHALL record every prompt layer whose text contributed to its composed system prompt, by
name, in composition order, and with how it was resolved — chosen by the selected profile or named
by a default. The record SHALL ride the existing prompt-section entry, so the session format and its
schema do not change and a file written by an older binary still loads: the class layer's entry is a
`prompt-class` section whose text carries the resolved class and `chosen` or `defaulted`. A class
that ships no overlay contributes no text, so it records nothing and the session of an unset,
`standard` or unknown class is exactly what it was; the record appears when a class layer composes.
The record SHALL be written by every composition path (print, interactive and ACP) on the session
that composition belongs to, and SHALL be written for no other session. It SHALL be distinct from a
mode layer's `layers` entry: a session may carry both, a class entry is written on every path when a
class layer contributes, and a mode entry is written only where a mode layer composes. The record
SHALL NOT be replayed as instruction: a resume recomposes from the current binary and records the
layers it now runs with, unlike the `system` and `system-append` directive sections, which replay. A
composition whose prompt is replaced by `--system-prompt` carries no layer and SHALL record none. A
recomposition that resolves the same record SHALL NOT append a duplicate entry; one that resolves a
different record SHALL append the new one after the old.

#### Scenario: A selected class layer is recorded

- **GIVEN** a profile with `promptClass` set to `small` and a fresh session
- **WHEN** the system prompt is composed for that profile
- **THEN** the session carries one `prompt-class` prompt-section entry reading `small (chosen)`, and
  the composition carries the small overlay

#### Scenario: A defaulted class layer says so

- **GIVEN** a resolved class of `small` that no profile named, such as a family default
- **WHEN** the system prompt is composed for it
- **THEN** the session's `prompt-class` entry reads `small (defaulted)`

#### Scenario: A class that ships no overlay records nothing

- **GIVEN** a profile without `promptClass`, or one naming `frontier`
- **WHEN** the system prompt is composed for it
- **THEN** the composed prompt is the base prompt and the session carries no `prompt-class` entry

#### Scenario: A replaced prompt records no class

- **GIVEN** a launch that replaces the system prompt through `--system-prompt`
- **WHEN** the run composes and records its prompt
- **THEN** the session carries no `prompt-class` entry, because no class layer composed

#### Scenario: A recomposition with the same layer adds no duplicate

- **GIVEN** a session whose composition already recorded its class layer
- **WHEN** a further composition resolves the same record
- **THEN** the session still carries exactly one `prompt-class` entry

#### Scenario: The record is not instruction

- **GIVEN** a resumed session whose last `prompt-class` entry names `small`
- **WHEN** the session resumes with a profile that resolves to `standard`
- **THEN** the composed prompt carries no small overlay and records no class layer, because none
  composed

#### Scenario: The class record does not replace a mode record

- **GIVEN** a session that already carries a `layers` prompt-section entry
- **WHEN** the class layer for a profile selecting `small` composes on it
- **THEN** the session carries the existing `layers` entry unchanged and a separate `prompt-class`
  entry reading `small (chosen)`

#### Scenario: Each composition path records it

- **GIVEN** a print run, an interactive session and an ACP session with a profile selecting `small`
- **WHEN** each composes its system prompt
- **THEN** each one's session file carries the `prompt-class` entry reading `small (chosen)`

### Requirement: Meter layer record

A run SHALL record the meter layers that composed it: each contributing layer by name and in
composition order, whether it was shipped (defaulted) or chosen by the person, the project or an
overlay, and both layers' final on/off — the model-context layer and the TUI layer. A shipped default
that contributes SHALL be recorded as a defaulted layer: an interactive run's TUI layer is on by
default, so an interactive run that configured nothing SHALL record that defaulted footer layer and
both final states. An explicitly selected footer state SHALL itself be a recorded layer, so a run
whose model layer is unconfigured and whose `meter.footer` is set records that layer and both final
states. The record SHALL ride the existing prompt-section entry under the section name
`meter-layers`, so the session format gains no entry type and needs no version bump. The record
SHALL NOT contain the meter's rendered text or its per-turn numbers: the meter is display and
context, not history, and a resume recomposes the layers from the current binary and records the
layers it now runs with rather than replaying a stored meter.

A run in which no layer contributed SHALL record nothing: a print run with no meter setting has no
footer to show and its model layer stays off, so its session's entries stay as they were. A resume
or model change SHALL record the layers it now resolves, appending the record when it differs from
the last one: a recomposition that resolves the same record SHALL NOT append a duplicate entry, so a
rewind — which rebuilds the harness without resolving anything new — adds none, and the entry the
person moved to stays the session's active leaf. One that resolves a different record SHALL append
the new one after the old. A session SHALL print its latest meter layer record without a model call.

#### Scenario: A run with the model meter on records its layers

- **GIVEN** a session whose settings select the model-context meter and add a matching overlay row
- **WHEN** the harness is composed and the session is read back
- **THEN** one `meter-layers` prompt-section entry names the plain setting and the row in
  composition order, marks each as chosen, says the model layer is on, and states the footer
  layer's final on/off

#### Scenario: A footer-only configuration records both layers

- **GIVEN** a session whose settings set `meter.footer` false and leave the model layer unconfigured
- **WHEN** the harness is composed and the session is read back
- **THEN** one `meter-layers` entry names the footer layer as chosen, says the model layer is off,
  and says the footer layer is off

#### Scenario: The record carries no meter text

- **GIVEN** a session whose model meter is on
- **WHEN** the session file is read back
- **THEN** the `meter-layers` entry holds no rendered meter text or turn numbers, and no message
  entry carries the meter

#### Scenario: An unconfigured interactive run records its defaulted footer

- **GIVEN** a session whose settings do not mention the meter
- **WHEN** an interactive harness is composed and the session is read back
- **THEN** one `meter-layers` entry names `meter.footer` as defaulted, says the model layer is off,
  and says the footer layer is on

#### Scenario: An unconfigured print run records nothing

- **GIVEN** a session whose settings do not mention the meter
- **WHEN** a print harness is composed
- **THEN** no `meter-layers` entry is written, because print mode has no footer to show and its
  model layer stays off

#### Scenario: A recomposition with the same layers adds no duplicate

- **GIVEN** a session whose file already records its meter layers
- **WHEN** the run recomposes the meter without resolving anything new, as a rewind does
- **THEN** the session still carries exactly one `meter-layers` entry and the entry the person's
  rewind moved to stays the active leaf

#### Scenario: A recomposition that resolves another record appends it

- **GIVEN** a session whose file records the layers of a run with the model meter off
- **WHEN** the run recomposes with `meter.footer` changed and reads the session back
- **THEN** the file carries two `meter-layers` entries and the latest one states the new layers

#### Scenario: The session prints its layers without a model call

- **GIVEN** a session with a recorded `meter-layers` entry
- **WHEN** the person runs `/session`
- **THEN** the report shows the layer record, and the model's request count is unchanged

### Requirement: Session entry kinds are a closed set

`SessionEntry` SHALL be a C# 15 closed hierarchy: every direct entry record is sealed, the set of
entry kinds is fixed at compile time, and a consumer's switch over the entries is exhaustive without
a fallback arm. Adding an entry kind SHALL fail the build until every exhaustive match handles it.
The runtime boundary SHALL keep rejecting data the code does not know: the parser SHALL still refuse
an unknown `type` discriminator with an actionable error, because a session file written by a newer
Lunate or edited by hand can carry one.

#### Scenario: A consumer's switch covers every entry kind

- **GIVEN** the twelve entry records a session file can contain
- **WHEN** a consumer matches a `SessionEntry` with no fallback arm
- **THEN** it compiles, and a new entry kind fails that match until it is handled

#### Scenario: An unknown entry discriminator is still refused

- **GIVEN** a session line whose `type` is not one of the declared kinds
- **WHEN** the session is parsed
- **THEN** loading fails with an actionable error naming the file and line

### Requirement: Run size record

A run with a named model attached to a session SHALL record the resolved model context window,
spill threshold and read window on the session as a prompt-section entry under the section name
`run-sizes`, so the session format gains no entry kind and needs no schema bump. The record SHALL state all three
resolved values, marking the context window unknown when the model's window could not be resolved;
an explicitly overridden value SHALL be recorded as resolved. A run whose resolved record matches
the last `run-sizes` record SHALL NOT append a duplicate. `/session` SHALL print the latest
`run-sizes` record without a model call.

#### Scenario: A run records its resolved sizes

- **GIVEN** a session run with a named model whose catalog context window is 128,000
- **WHEN** the run starts
- **THEN** the session file carries a `run-sizes` prompt-section entry naming the 128,000 window,
  the resolved spill threshold and the resolved read window

#### Scenario: Overridden sizes are recorded as resolved

- **GIVEN** a named-model session run whose settings override the spill threshold and read window
- **WHEN** the run starts
- **THEN** the `run-sizes` record carries the overridden values, not the derived ones

#### Scenario: An unknown window records the fallback

- **GIVEN** a named-model session run whose model has no resolvable context window
- **WHEN** the run starts
- **THEN** the `run-sizes` record marks the window unknown and states the 2,000 token and line
  fallbacks

#### Scenario: A recomposition with the same sizes adds no duplicate

- **GIVEN** a session whose latest `run-sizes` entry holds the run's resolved sizes
- **WHEN** another run resolves the same record
- **THEN** the session still carries exactly one matching latest `run-sizes` entry

#### Scenario: The session summary prints the sizes without a model call

- **GIVEN** a session with a recorded `run-sizes` entry
- **WHEN** the person runs `/session`
- **THEN** the report shows the recorded context window, spill threshold and read window, and the
  model's request count is unchanged
