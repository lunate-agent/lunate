# Changelog

Notable changes to Lunate, one section per release. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project aims to use
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). Versions are tagged on
[GitHub Releases](https://github.com/lunate-agent/lunate/releases); the release process itself is in
[`docs/dev/distribution.md`](docs/dev/distribution.md).

## [Unreleased]

## [0.12.0] - 2026-12-24

### Changed

- A recursive file watcher keeps the `semantic_search` index current while a session runs: edits, creates, deletes and renames re-embed only the changed or new chunks and update the cache in the background. (#1198).

- `semantic_search` now chunks code files by their symbols and structural regions — brace-delimited declarations and Python indentation-delimited definitions — instead of fixed 40-line windows, while Markdown sections and bounded text chunks are unchanged. (#1198).

- The `semantic_search` index cache is now a SQLite database under the user state root; `lunate index status` and `lunate index clear` report and clear it as before. (#1198).

- The approval prompt's selection now wraps to one of `yes`, `no` or `always this session` when an out-of-range choice is applied, and an MCP server's tool exposure overrides match listed tool names by exact case, reporting any override that names no listed tool (#1199).

- The distribution runbook now states that the nightly is expected to be red on the `channel manifests`
  and `generated docs regions` steps between a release and the channel pull request that fills its
  manifests and README line, which clears it (#1204).

### Fixed

- A SWE-bench instance that ends with no session is now reported as an infrastructure failure in
  the run summary and its report, counted apart from resolved and unresolved instances, instead of
  as a capability loss (#1206).

- The SWE-bench comparison gate refuses to give a verdict on a set containing an infrastructure
  failure and names the missing instances, and a run holding one reports incomplete and exits
  nonzero (#1206).

- A stale container name left by an earlier run is detected before the sample starts and reported
  with its container id, rather than surfacing as a per-instance failure mid-run (#1206).

### Development

- The changelog assembler accepts `### Development` fragments and emits their entries after `### Fixed`, so eval and dev-tooling changes no longer fail the changelog gate (#1203).

## [0.11.0] - 2026-12-16

### Added

- An eval run records the build it ran: each instance's evidence carries the Lunate binary's own
  `--version` output in `lunate-version.txt` and its `run.json` entry records that build as
  `lunateVersion`, so a run's numbers can be traced to the tool that produced them (#1169).

- The eval report prints each arm's recorded build in a `Build` column and flags an arm whose build
  names another commit than the head the run expected, so a measurement taken with a different binary
  cannot read as one taken with the head (#1169).

### Changed

- `Lunate.Agent` exposes its session entries and the tool-calling outcome as closed types, so code
  that matches them gets an exhaustive, compiler-checked `switch`; a new entry kind or tool-calling
  outcome fails the build until it is handled instead of reaching a consumer at run time (#1191).

- A tool-result spill reports exactly one outcome, so a failed write no longer travels with a spill
  pointer, and a clipboard grab that produced no image is refused instead of being validated as
  image data (#1191).

- Background job state, the bash guard's platform and probe state, `/copy` message roles, setup-wizard usage routes, Mermaid drawing cells, doctor credentials, meter overlay modes and package content kinds are now closed types, so contradictory states cannot be constructed; the text, JSON and manifest output they produce is unchanged. (#1193)

- The Mermaid renderer's result is now one of exactly two documented outcomes — the drawing or the
  reason the source was not drawn — and its sequence statements are a closed set, so a host (the TUI
  included) cannot silently drop a new result or statement; it fails to compile instead (#1194).

- The doc-search eval can now measure the `-p` print overlay against the base prompt it composes on:
  a run definition may name the `base` and `overlay` pair, the overlay arm's prepared home sets
  `printOverlay: true`, and the summary records the row per question and per arm (#1196).

- A doc-search definition still names one chat model, so the two-model overlay comparison is two
  definitions, one per model, and an unknown arm id is still refused (#1196).

### Fixed

- The install documentation now names `https://github.com/lunate-agent/lunate/releases` as the default
  release base — the same base a plain `sh install.sh` or `irm <url> | iex` install fetches from — so the
  documented default and the one the scripts use agree (#1168).

- Resuming or rewinding a session that recorded a model-usage entry (such as a decision call) no
  longer drops the conversation before it: the usage entry stays on the active `parentId` chain, so
  the full history reaches the model again (#1170).

- A newly added standard project `mcp.json`, or the same config file in another worktree with different
  content, is asked about instead of being recorded as approved, so its servers never start without a
  decision. Trusting one project config file no longer answers another (#1171).

- An install store whose `packages` directory cannot be read no longer makes a user-scope extension look
  hand-placed: the extension is refused with the broken store named instead of loading without the install
  trust question (#1171).

- A single-file extension whose restore changes only a resolved asset, a dependency edge or a feed source
  asks again before the new graph is written and bound, instead of treating it as the resolution you
  approved (#1171).

- The first trust question for a project extension no longer says its files changed just because a different
  extension of the repository was trusted. An approval also no longer loads a directory whose files changed
  while the question was on screen without asking about the new bytes (#1171).

- A `bash` command that backgrounds a child and exits no longer hangs the tool call: the command's end
  now ends the process group it left behind and the call returns the shell's exit code, instead of
  waiting for output that only the leftover child could close (#1172).

- A background job whose shell exits while a child it started keeps running is now ended properly:
  `bash_kill`, the job's own timeout and the end of the session all kill that child and wait for it,
  so no descendant of a finished job outlives it (#1172).

- Releasing Lunate no longer stalls the fixes queued behind the release, so the next version ships
  when its fixes are ready instead of waiting on the release in front of it (#1175).

- Automatic compaction now measures the request as it will actually be sent, so a stale read or
  masked tool result is projected before the size trigger decides — a turn whose large read is
  about to shrink no longer pays for an unnecessary summarization (#1177).

- A run whose compaction summarization reaches the cost limit stops before the chat request it
  preceded, instead of spending past the cap on one more model call (#1177).

- When a model response that reaches the run's cost or wall-clock limit carries tool calls, those
  calls are recorded as unstarted results in the session, so resuming the conversation no longer
  sends a request with unanswered function calls (#1177).

- A configured provider instance no longer sends its credential to a vendor endpoint it never
  declared: when a model speaks an API family the instance declares no URL for, the profile is
  refused and the refusal names the `baseUrls` key to add. The preset's per-family URLs apply only
  to an install with no entry for that kind, the built-in default provider, so System One still
  routes there (#1178).

- A `bash` command whose shell is killed by a signal now reports the shell's conventional exit code,
  `128 + signal` (143 for SIGTERM), and is an error result, instead of a successful exit 0. The same
  exit code reaches `bash_output` for a background job whose shell dies from a signal (#1179).

- An MCP server that answers the handshake and then never answers its first tool listing now fails
  at the startup stall bound with the `stopped responding` error and stops its process, instead of
  leaving the listing, the tool call behind it and disposal pending for ever (#1180).

- A remote extension whose child stops reading its stdin no longer hangs the session's end: the call
  timeout now covers writing the request frame, and a cancelled call's `$/cancelRequest` cannot block
  the shutdown grace, so the process tree is killed within the grace (#1180).

- Cancelling the first `bash` command in a container environment now cancels the container
  creation, including an in-progress image pull, removes a container the engine may already have
  created, and raises the cancellation instead of running the command after a two-minute wait
  (#1180).

- A search backend's `env:` credential is now treated as a known credential: when a search response
  echoes it, the value is redacted from tool history, session files and both the JSONL and HTML
  exports instead of being written out raw (#1181).

- A failed model check or discovery redacts the URL-encoded form of the credential as well as the raw
  value, so a provider error that quotes the request URI no longer prints the key (#1181).

- An HTML export redacts a credential that appears in an assistant entry's recorded model id, as the
  JSONL export already did (#1181).

- On Windows, a stripped credential can no longer return to a child process through an inherited
  variable whose name differs from the declared name only in case (#1181).

- A guarded `bash` command can no longer read `auth.json` when the credential file is written
  after the session's first guarded command, as a login does: the Linux bubblewrap plan asks for
  the read-deny mask whether or not the file exists yet, and a guard that resolved before the file
  appeared resolves again as soon as it does (#1182).

- A Docker or Podman `run` command that bind-mounts the state root now always asks for approval,
  even when global options come before the subcommand (`docker --context remote run -v …`,
  `podman --url … run …`) or with the `container` group (`docker container run`), instead of
  inheriting a remembered allow-always grant (#1183).

- `-p` now reports a run that stopped at its token budget as a finished run: stderr names the token
  limit and the exit code stays 1, instead of claiming the run "ended without a finish event" after
  `RunFinished` had already arrived (#1184).

- The setup wizard's model check now refuses a model whose API family is unset or unknown, naming the value and the supported families, instead of sending the check through OpenAI chat and reporting that provider's answer (#1192).

## [0.10.0] - 2026-12-13

### Added

- `semantic_search` warms its index in the background at session start in every frontend, so the
  first search no longer pays the walk and a search issued before the warm-up is ready answers from
  the chunks already embedded and reports how far the index has got. The code chunk cap becomes the
  user-scoped `tools.semanticSearch.maxChunks` setting (2,000 by default), a capped result says the
  index is incomplete, `lunate index status` and `lunate index clear` report and delete this
  workspace's cached index, and the docs state that enabling the tool uploads the workspace to the
  embeddings provider ([ADR-0047](adr/0047-semantic-index-warm-at-session-start.md)) (#1107).

- `lunate doctor` reports what a tool-backed run actually has in the current environment, not only
  the user's setup: the bash guard a run would resolve — its mechanism, probe result and the notice a
  run prints, including the "bubblewrap was not found … this command runs unconfined" case — the
  built-in tool names a `-p` run is actually offered here, with a configured tool it cannot register
  (`semantic_search` without a resolvable embeddings binding or with an unset usage credential)
  named separately with the reason, and the home the CLI bound with whether `LUNATE_HOME` supplied
  it. All of it appears in the text report and the `--json` object (`toolsNotOffered` carries the
  withheld names), stays offline and secret-free, and never changes the exit code (#1115).

- **The #860 fifty-instance three-arm results are committed as evidence.** The three runs'
  per-instance rows are in `eval/swebench/runs/fifty-instance-off-baseline/summary.json` (off, 9/50,
  $0.796574), `eval/swebench/runs/fifty-instance-on-2/summary.json` (on, 7/50, $0.718890) and
  `eval/swebench/runs/fifty-instance-baseline-3/summary.json` (baseline, 27 attempted, 24 resolved,
  never padded to 50), each row carrying resolved, steps, spend, tokens, wall time, the
  `semantic_search` call count where the arm has the tool and a repository-relative `workDir`. The off
  and on runs also commit their per-instance predictions and official reports; the baseline's were not
  retained and its README names the two artifacts that survive rather than reconstructing the rest
  (#1122).

- **The combined view is the headline** in `eval/swebench/runs/framed-arms-1094/views.json`/`views.md`:
  each Lunate arm on all 50 with #1105's rerun rows substituted for the instances it lost to the
  collector defect (framed 22/50, framed-minimal 20/50, off-fresh 16/50), and the same rows on the 27
  the baseline attempted, beside the baseline. The all-50 and baseline-27 views as the runs ran, the
  clean 16 and the 15 collector-affected instances stay as cross-checks, and every view now carries
  the off, on and baseline per-instance rows. The keep/remove reading keeps `semantic_search` opt-in
  and off by default: 0 calls in 50 by both SWE-bench arms, and the doc-search hint beat the grep hint
  17 to 15 of 25 questions (#1122).

- **The committed views carry limit hits recomputed as `steps == 50`.** The harness's per-row
  `limit` field is null in every row of every committed summary, so the previous counter could only
  print 0. The framed run now reads framed 31, framed-minimal 25, off-fresh 35, the combined view 28,
  27 and 38, the off arm 37 and the on arm 27, matching the card's binding Decision of 2026-12-09
  (#1122).

- **ADR-0048 records the prompt-overlay decision.** The system prompt becomes a minimal base plus a
  class overlay (`frontier` / `standard` / `small`), an optional model-family tweak and a mode overlay
  (interactive / `-p`), where a layer may change prompt text, the tool set and limits (the step
  ceiling, which a shipped layer may raise and a user layer may only lower, and the meter); the
  profile gains `promptClass` with per-known-family defaults that settings and the project may
  override, the family tweak following the model id; overlays ship in the binary and update by
  release, users add their own through settings or the project, and nothing is fetched from a remote
  repository at runtime; a session records — and can print — the layers it ran with; and a shipped
  overlay must beat the base prompt for its class in a committed, paired measurement on the doc-search
  set and on a SWE-bench sample — the same instances or questions, one reference model per class, one
  cost cap, the layer as the only difference — by at least 3 more resolved and at most 1 lost, in its
  own mode for a mode overlay, for every shipped layer alike.
  [ADR-0048](adr/0048-prompt-overlays.md) is the record, not the implementation: the meter, the
  `-p` mode overlay and the locator land in their own cards (#1126, #1129).

- **The turn meter has two independent layers.** `meter.footer` (default `true`) shows the person
  the run's steps used and remaining, the turn's spend and the run's elapsed time
  (`[meter] steps 3/50 · 47 left · $0.0123 · 1m02s`) as one status-footer segment after the cost
  segment; `meter.enabled` (default **`false`**) puts the same line in the model's context,
  appended as one transient message that never enters the history, the session or the system
  prompt, so with it off the request is byte-for-byte the unmetered one and the cached prefix never
  moves. A run can carry the footer meter while the model layer stays off. Both settings are
  accepted at the user and the project scope alike, because whether the model meter runs is one of
  the layer effects ADR-0048 decision 2 names; a project's field replaces the user's and its rows
  compose after the user's. Spend is the turn's priced usage over the main run and its subagents,
  with `unpriced` and `<$0.0001` following the footer's money rules (#1134).

- **The meter is overlay-controlled.** `meter.text` is one template for both layers, and the
  resolved value follows [ADR-0048](adr/0048-prompt-overlays.md)'s composition order, so a
  class or mode overlay can switch the model layer and change its text. A user's own overlay rows
  are settings too: `meter.overlays` maps a layer name to the `class` or `mode` it applies to and
  the `enabled`/`text` it changes, validated at load (an unknown class or mode, a row that names
  neither, and a row's text get the same refusal as `meter.text`), and composed after the plain
  keys so a narrower row can correct the person's default (#1134).

- **The run's prompt class selects the class rows.** `profiles.<id>.promptClass` (`frontier`,
  `standard` or `small`, default `standard`, user or project scope) is resolved from the chat profile
  the run selected — the profile the frontend resolved, including one picked by `--model` or `/model`
  — and handed to the meter, so a class overlay applies to a real run rather than only to an injected
  table and a run built on another profile never takes the configured chat usage's class. The meter
  keeps that one class for the run: routing selects the prompt's class layer per model call and does
  not re-resolve the meter (#1134).

- **The session records the meter layers it ran with.** The run appends a `meter-layers`
  prompt-section entry naming each contributing layer in composition order, defaulted or chosen, and
  both layers' final on/off. A shipped default that contributes is recorded as defaulted: an
  interactive run's footer layer is on by default, so a run that configured nothing still records
  `meter.footer (defaulted)` rather than leaving the record empty. An explicitly set `meter.footer`
  is a layer of its own, so a footer-only run records it too. A print run with no meter setting
  records nothing, because it shows no footer and its model layer stays off. The entry carries no
  meter text or per-turn numbers and adds no new entry type; `/session` prints the latest record
  without a model call. The record is written once per distinct resolution, the convention the
  prompt-class and `layers` records already follow: a rewind rebuilds the harness without resolving
  anything new, and a second identical record would become the session's active leaf and move it off
  the entry the person moved to. Because an interactive session records at composition, the record
  leads its file — entry ids start one later and `/tree` rows sit one level deeper, with the record
  itself drawing no row (#1134).

- The same change corrects ADR-0048's Context sentence: the 1,000-token budget covers Lunate's own
  text only, with the `AGENTS.md` chain and the project notes substituted into the base and measured
  separately, as the record's decision 7 says (#1134).

- **Routing follows the class of the profile it selects.** When the routing consumer chooses a
  different chat profile for a model call, the prompt class is resolved and composed from that
  routed profile before the request is sent, and the session records that class rather than the
  profile configured before the run. A routed profile without a shipped overlay composes the base
  prompt and records no class layer (#1111).

- **The system prompt gains a `small` class overlay, and it carries the locator line.** A profile
  may set `promptClass` to `frontier`, `standard` or `small` (absent means `standard`, which ships
  no overlay and composes the base prompt exactly as before); the composer appends the class's
  shipped overlay after the base template, and the 1,000-token ceiling now covers the base plus
  every shipped overlay. The `small` overlay's first line is the doc-search eval's grep hint as
  product text: find the file that owns the answer, then read it. `--system-prompt` still replaces
  the whole composition and `--append-system-prompt` still appends last. Class overlays travel in
  the binary, so a release changes them and nothing is read from disk or the network. The class
  overlay composes on print, interactive and ACP and before any mode overlay, so an existing
  `printOverlay` composition gains the class section before its `print` section rather than
  instead of it. [ADR-0048](adr/0048-prompt-overlays.md) owns the decision (#1111).

- **The doc-search eval has a fifth arm, `tool-off-small-class`.** Its prepared home sets the chat
  profile's `promptClass` to `small` and names no tool, so the locator instruction reaches the model
  through the product's composed prompt instead of the run definition's `hint`; every question row
  and arm report now records the prompt class beside the hint and its locator (#1111).

- **A session records the prompt layer it composed with.** When a class overlay contributes text,
  the composition writes a `prompt-class` prompt section reading the class and `(chosen)` or
  `(defaulted)` on the session it belongs to — print, interactive and ACP alike — reusing the
  existing section entry, so the session format does not move. A class that ships no overlay and a
  `--system-prompt` replacement record none, the entry appends only when it changes, and a resume
  recomposes from the current binary instead of replaying it. The `prompt-class` entry is separate
  from the mode layer's `layers` entry (#1136), so one session can carry both without either
  replacing the other (#1111).

### Changed

- **The README and the install docs name the .NET 11 runtime requirement of the `dotnet tool`
  route, and recommend the self-contained installs as the default.** `dotnet tool install --global
  lunate` succeeds on a machine without .NET 11, and the command then exits with `You must install
  or update .NET to run this application`; `lunate doctor` is the same framework-dependent binary,
  so it could not explain why. The install pages now lead with the self-contained routes — the
  install scripts, Homebrew, Scoop and winget — and
  [the quickstart](docs/quickstart.md#install-as-a-net-tool) carries an *Install as a .NET tool*
  section that checks `dotnet --list-runtimes`, shows the failure, and names the fix when the
  runtime is missing. [Troubleshooting](docs/troubleshooting.md) lists that message beside its
  cause and next step (#1114).

- **The red `verify (windows-latest, 2/4)` on `main` was the semantic-search usage race `#1120` had
  already fixed, and this pull request records the triage instead of a second change.** Run
  `48024903481` ran commit `06775797`, which predates that fix: the leg failed in both attempts, and
  its annotations name
  `Lunate.Coding.Tests.SemanticSearchSessionTests.A_search_records_an_embeddings_usage_the_cost_report_shows`
  — a search sent before the session's background warm-up published a chunk has nothing to rank, so
  it spends no query embedding and charges the run nothing
  ([ADR-0047](adr/0047-semantic-index-warm-at-session-start.md)), which is why `/cost` showed no
  embeddings usage. `#1120` waits for the warm-up's cache write before the prompt, and the same job
  on `main` at `9d0c73cd` — run `48041095818`, whose base carries it — is green, so this branch needs
  no tree change; the fix's line is `changes/1120.md` (#1125).

- **A `-p` run is composed for a mode with nobody in it, and the mode layer is selectable.** A print
  run withholds the tools that need a person — `ask_user`, `todo`, `web_search`, `web_fetch`, any
  `web_…` tool a source contributes, and the provider-native search that would replace the local one
  — so a model can no longer call what no one can answer, watch or grant, and `--tools` still only
  narrows what the mode offers. The prompt is now a base plus the `print` overlay
  ([ADR-0048](adr/0048-prompt-overlays.md)), which merges **off by default**: the `printOverlay`
  settings row in `~/.lunate/settings.json` turns it on by name, a `-p` run with the row composes the
  section after the base prompt, and with the row unset (or off) a `-p` composition is the base prompt
  byte for byte. The switch is user-settings only: a cloned repository must not change the prompt the
  run composes, so a present `printOverlay` row in the workspace's `.lunate/settings.json` is ignored
  — the run reports it as one warning and composes what the user chose, and the row neither selects
  the layer nor turns the user's selection off nor refuses the run. The interactive session and ACP
  never compose the section, and the withheld tool set is the
  mode's own and needs no setting. The appended section defines the stop as the card asks: the
  targeted test that reproduces the issue passes first, then the tests covering the changed files, and
  where the repository's full suite cannot run the targeted test is the verification; after that the
  model answers briefly and stops instead of re-reading, re-running or polishing. An invented call to
  a withheld name is the loop's ordinary unknown-tool result rather than a question nobody answers.
  `lunate doctor`'s print-run tool list and
  [print mode](docs/print.md#what-a-headless-run-is-offered) name the narrowed set (#1136).
  A print run's session also records the prompt layers it composed, in order, as a `layers`
  prompt-section entry — `base`, then `print` when the row turned the section on — so the session
  names what it ran with; a resume recomposes from the binary and records a changed selection, and a
  `--system-prompt` replacement records no layer because it owns the whole prompt (#1136).

- The #1044 frontier comparison is committed as evidence: on the opencode-go route both arms resolve 16 of the 25
  instances they both ran, with Lunate at 2.76x the steps (#1139).

- The #1044 frontier comparison's run definition is committed as `eval/swebench/frontier.json`, in
  the shape of `run.json`: the `semantic-search-off` Lunate arm and the mini-swe-agent baseline on
  `opencode-go/gpt-6-luna` over the run's 27-instance sample, with `providerBalance` naming
  opencode-go's quota endpoint and the baseline alias's price pinned in the definition. The next
  frontier run passes the committed definition instead of the host config that named none, so its
  pre-flight records and prints the binding rolling window and its reset time instead of
  `provider balance not checked`. A test runs the committed file as it stands against a canned quota
  body — its endpoint, its arms, its 27 instances — and asserts the one request, `checked: true`,
  the window, the reset and the log line; a second removes that endpoint while keeping the
  opencode-go arms and asserts the provider is recorded `checked: false` with its reason in the
  summary and the log (#1142).

- **The `-p` overlay carries the workflow, in four steps.** The `print` mode section now says to
  reproduce the problem first by running the command or the test that fails and reading its output,
  then fix it with the smallest change that addresses what was reproduced, then verify with the
  targeted test that reproduces the issue and then the tests over the changed files — where the
  repository's full suite cannot run, the targeted test is the verification — and then stop when the
  fix is verified. That last step is the #1110 stop, reworded as the fourth step rather than the
  whole text. The section still merges off by default, still composes only in a `-p` run, and is
  still selected only by the user settings `printOverlay` row; a project row is still ignored with
  one warning ([print mode](docs/print.md#what-a-headless-run-is-offered), [ADR-0048](adr/0048-prompt-overlays.md)) (#1151).

- **A `-p` run offers exactly `read`, `write`, `edit` and `bash`.** The mode's tool table is now an
  allowlist instead of a denylist, so `ask_user`, `todo`, `web_search`, `web_fetch`, `bash_output`,
  `bash_kill`, `remember`, a configured `grep`/`find`/`ls`/`semantic_search`, `generate_image`, a
  Roslyn `cs_*` tool, every extension- or MCP-provided tool and the decision layer's `decide` are
  not declared and not callable, whatever source contributes them. The decision profile still runs
  approvals and routing when configured, but `decisions.tool` has no effect in `-p`: the harness is
  not asked to add the information tool, and the prompt names only the four. A configured
  `semantic_search` is still resolved and still refuses the startup without a bindable
  `usages.embeddings` profile before it is withheld; `--tools` still only narrows the four.
  `lunate doctor` follows the same table: its list is the four, and a configured tool the mode
  withholds — `decide` included — is reported as not offered with the mode's reason instead of being
  claimed. The `decisions.tool` row in `settings-schema.json` says so too, so the generated
  configuration reference carries it: the row is rendered by `scripts/docs-sync`, and editing
  `docs/settings.md` by hand leaves the page stale against the schema it mirrors. The four-step text
  and the limit are the #1044 comparison's two findings, measured at 16 of 24 against the unframed
  15 of 24 at 479 steps against 784
  ([print mode](docs/print.md#what-a-headless-run-is-offered)) (#1151).

- **The gate's arms, and the report its result is read on, are committed as data.**
  `eval/swebench/print-overlay.json` names four arms — overlay on and off on
  `opencode-go/gpt-6-luna` and on the budget model — over the 27 instances the #1044 comparison ran,
  under one $7.50 cap, with the overlay's row written into the on arm's prepared home and recorded in
  the per-instance row, the arm summary and the rendered report beside framing and tools. The summary
  now carries what ADR-0048 decision 6 is read on: each arm's input/output token lanes, its steps
  split into `explore`, `edit`, `verify` and `after-fix` with each phase's token lanes (a step is one
  model call, so the four counts add up to the arm's steps, and the split is read from the run's own
  event stream); the paired gains and losses against the unframed arm with the +3-resolved / at most
  1-lost verdict, `incomplete` rather than passed for a short arm; and the reference line the
  definition names — `1044-frontier-framed`, 16 of 24 at 479 steps, phases explore 419 -> 271, edit
  116 -> 53, verify 44 -> 45, after-fix 166 -> 110 — printed as the reference, never as the base
  ([ADR-0048](adr/0048-prompt-overlays.md)) (#1151).

- **The gate has no result in this change, and the fourth acceptance check is reported not met.**
  The four arms and the report its numbers are read on are committed, so the run is one command:
  `python3 scripts/eval/swebench_run.py --config eval/swebench/print-overlay.json --arm lunate
  --lunate-bin artifacts/linux-x64/lunate`, after `dotnet publish src/Lunate.Coding -c Release
  -r linux-x64 --self-contained true -p:PublishSingleFile=true -o artifacts/linux-x64`; it writes the
  on/off rows, the per-phase steps and token lanes and the ADR-0048 verdict into the run's
  `summary.json` and `summary.md`, which are committed beside the definition. What it needs, and
  where from: a container engine that can run the 27 official `swebench/*` `linux/amd64` images (a
  Docker daemon, or a podman machine — on an arm64 host under QEMU, with
  `DOTNET_EnableWriteXorExecute=0`), the official `swebench` evaluation package in the evaluating
  interpreter, an `OPENCODE_GO_API_KEY` with the quota the $7.50 cap needs for four arms, and the
  hours 27 instances x four arms at up to 30 minutes each take. This session has none of them, and it
  has no access to the eval host that ran #1044. Running the committed command here, in a scratch run
  tree, got through the offline pre-flights — all four arms resolved to catalog prices
  (`preflight/pricing/pricing.json` names `opencode-go/deepseek-v4.1-flash` and
  `opencode-go/gpt-6-luna` for both overlay states) — then recorded the allowance as unchecked,
  `the credential variable 'OPENCODE_GO_API_KEY' is not set`, and stopped at the patch-collector
  pre-flight with `unable to connect to Podman socket: ... connect: no such file or directory`: no
  Docker daemon answers, there is no podman machine, and creating a VM is out of bounds here, so not
  one instance ran. The resolved/lost outcome, the per-phase steps and tokens beside the unframed arm
  and the verdict therefore stay absent, and this check stays not met until that run happens on a
  host that has the engine and the credential and its summary is committed (#1151).

### Fixed

- `perf (macos-latest)` reads the head against the previous release in both measurement orders, so a
  runner that gets busier (or quieter) across the four passes no longer reddens `main` on unchanged
  code. Run 47501549878's two attempts failed twice at `31089fd7` — a head whose only difference from
  the 0.9.0 release it was compared with is a docs commit — at head floors 216 and 297 ms against
  release floors 122 and 155 ms, while a local publish of the same head measured 116 ms against the
  release's 125 ms and the same job had measured it at 91 against 83 ms two hours earlier. The release
  owns the first, quietest pass and each binary's floor was the faster of its two, so the drift read
  as the head's regression; the step now fails only when the head is over the margin against the
  release pass measured before it **and** against the release pass measured after it, and every
  message names both order ratios ([ADR 0005's third
  addendum](adr/0005-addendum-paired-order-verdict.md)) (#1102).

- **The SWE-bench patch collector runs on the images' Python 3.6.** #1091 deferred the collector's
  annotation with `from __future__ import annotations`, a 3.7 feature, so the images that ship 3.6 died
  on the collector's first line with `SyntaxError: future feature annotations is not defined` and
  recorded `patch collector failed (exit 1)` for a patch the model wrote — 15 of 50 instances on
  `framed-arms-1094`. The return type is now a quoted string, which 3.6 never evaluates, and the
  `subprocess.run` call names `stdout`/`stderr` pipes because `capture_output` and `text` are 3.7
  keywords that raise `TypeError` on 3.6. The check that pins the floor parses the collector as 3.6
  syntax and rejects the future import, an annotation that evaluates a PEP 585 subscript or a PEP 604
  union, a module-level PEP 585 subscript and either 3.7 `subprocess` keyword, so a later convenience
  cannot raise the floor again; it needs no interpreter, so every run enforces it. Where a 3.6
  interpreter exists (`LUNATE_PYTHON36` or `python3.6`) the collector is executed on it, and the
  pre-#1105 form is executed too, whose `SyntaxError` proves the interpreter's version (#1106).

- **The run preflights the patch collector in each Python version of the sample.** A static check
  pins the source, but the image's `python3` is what runs it, and the images disagree. Before the
  first sample instance spends, `swebench_run.py` now asks the adapter for a `--collector-preflight`
  over the whole sample: the adapter reads each image's `python3` version in that image and executes
  the collector once in a container of each distinct version, against the image's own `/testbed` with
  an empty baseline. A version that cannot run it, or an image whose version cannot be read, stops the
  run before any instance and names the version, the image, the instance it came from and the
  collector's own output; the record and evidence land under `preflight/collector/` in the run tree
  and a `--resume` over the same sample reuses a recorded pass. No model call, patch or prediction is
  made by the preflight, and a baseline-only or merge pass writes no collector and does not preflight
  it (#1106).

- **`verify (macos-latest, 1/2)` no longer reds on the index command tests.** The three tests wrote
  their semantic-index cache under the temp directory's own spelling and then ran `lunate index
  status` / `lunate index clear`, which resolve the workspace the way a session does: `Workspace`
  canonicalizes the working directory. On macOS `TMPDIR` is `/var/folders/...`, a symlink into
  `/private/var`, so the cache's workspace hash differed and the commands reported no cache (run
  48004469306, red in both attempts). The tests now key the cache by the same canonical root a
  session uses, and the local reproduction runs green through a symlinked `TMPDIR` (#1119).

- **The embeddings-usage session test waits for the index warm-up before its search, so
  `verify (windows-latest, 2/4)` no longer depends on a race.** The session starts the index warm-up
  in the background at composition; a search that arrives before the first chunk is published has
  nothing to rank, so by design it answers with the warm-up's progress and spends no query embedding
  — nothing for the run to charge and nothing for `/cost` to show. The test sent its prompt right
  after composition and relied on the warm-up winning that race, which it does on macOS but not on the
  Windows runner's slower temp-directory walk; it now waits for the warm-up's cache write first, as
  the warm-up test beside it already did (#1118, #1120).

- The semantic index hands out its own state instead of leaving callers to rebuild it, which is the
  one root cause behind the five red cards of 2026-12-08/09. The push that introduced the warm index
  (`95eb5e48`, #1107, run 48004469306) failed three jobs at once: `verify-powershell (windows)`
  (#1116, PR #1121), `verify (macos-latest, 1/2)` (#1117, PR #1119) and `verify (windows-latest,
  2/4)` (#1118, PR #1120); `06775797` reddened two more jobs in run 48024903481, `verify
  (windows-latest, 2/4)` (#1124, PR #1125) and `verify (macos-latest, 1/2)` (#1123, the duplicate
  of #1117 that #1119's fix also covers). The cache key was the spelling a caller passed, so macOS's
  `/var` → `/private/var` temp root named a second, empty cache (#1117, #1123);
  `SemanticIndexCache.FileFor` and `FilesFor` now key by the canonical workspace root a session
  resolves, so every spelling of a workspace is one cache.
  The warm-up's completion was not observable, so the usage test's search ran right after
  composition and lost the warm-up race on the slower Windows and PowerShell runners (#1116, #1118,
  #1124); `SemanticSearchTool.Warm` now returns the background task, `HarnessFactory` and
  `InteractiveSession` hand it out as `SemanticWarmUp`, and the test awaits it — with an embeddings
  wire that answers slowly, so the race is lost by construction without the wait. Composition and a
  search still never wait for the warm-up ([ADR-0047](adr/0047-semantic-index-warm-at-session-start.md))
  (#1127).

- A SWE-bench run now stops on a provider's billing or auth wall instead of spending its cap on
  instances that read as ordinary failures: the orchestrator asks each provider for its remaining
  balance/quota before the first instance and refuses to start below the run's cap, and an `HTTP
  401` or `402` stops the whole selected run after the instance in flight — no later instance of
  that arm and no baseline arm behind it starts — recorded as infrastructure at the instance, arm
  and summary level, with `summary.md` printing it (#1133).

- A `pricing` entry in a SWE-bench run definition is now the rate the run accounts at, not only the
  rate the pre-flight reads: a decision arm's chat model (its `main` entry), its decision model and a
  semantic-search arm's embeddings model are charged at the definition's rate from their own usage
  records' token lanes — even on a row that carries the arm's own cost-limit event, so the spend the
  cap compares is that rate — and the embeddings overlay states that rate, so a model priced only by
  the definition can no longer pass the pre-flight and then record as unpriced or be charged at a
  different catalog rate (#1132, #1135).

- A SWE-bench run now resolves a price for every model its definition names — whichever `--arm` the
  pass selects — before the first instance and refuses to start, naming the arm and the model, when
  one has none — an explicit `pricing` entry in the run definition or the catalog/registry price, with
  a baseline arm's entry pinning the price LiteLLM bills from and a semantic-search arm's embeddings
  model priced from the catalog entry its aggregator overlay copies. An unpriced row no longer reads
  as cap exhaustion: `capReached` is set only when priced spend reached the cap, and the summary
  reports `pricedSpendUsd`, `unpricedInstances` and `capBasis` beside it, so a run that stopped for an
  accounting reason no longer looks like a run that hit its budget — and a `--arm merge` re-derives
  `capReached` from the priced spend its arm files carry, so an arm file written when an unpriced row
  set the flag cannot carry a false cap into the merged summary (#1132, #1135).

- **The two remote-wire cancel tests no longer wait on the runner's scheduler.**
  `RemoteWireTests.A_call_timeout_sends_cancel_and_throws` and
  `RemoteExtensionTests.A_cancelled_hook_call_sends_a_cancel_request_to_the_child` waited 15 s for a
  peer's read loop to dispatch the request that observes the cancel, which is the runner's queue and
  not the wire: the merge queue's loaded `verify (ubuntu-latest, 4/4)` shard (run 48640140819) missed
  that window in both while the module's other 92 tests finished in the same 16 s, and the
  `TimeoutException` the first test catches is thrown only after the wire queued the
  `$/cancelRequest` for the call's id, so nothing was lost — only late. Both waits take the suite's
  60 s scheduling ceiling (`tests/Lunate.Extensibility.Remote.Tests/RemoteWaitBudget.cs`), the same
  bound `tests/Lunate.Coding.Tests/Process/WaitBudgets.cs` sizes its own waits by (#1132, #1135).

- **A red `verify-powershell (windows)` leg now names the step it stopped in, and the tests a failed
  pass named.** The bash gate has done both since #942/#948 — `report_failed_step` and
  `report_failed_tests` in `scripts/lib.sh` put the step, its exit status and its duration, and up to
  five failing test names, in the run's check-run annotations, because a job log on a public run
  answers "Sign in to view logs" to anyone without an account. The PowerShell twin never grew either
  half: `verify-powershell (windows)` went red on the push of `6a55db92` (#1137) at attempt 1 and
  again at attempt 2 with no annotation but "Process completed with exit code 1", no failing test and
  no phase, so the card could not be triaged from the run at all (#1143). `scripts/verify.ps1` tracks
  the step it is in and reports the failed one from its `finally` block,
  `scripts/verify-test-runner.ps1` carries the step and failing-test reports (tests, or a pass that
  named none attributed by its modules and the verdict it ended with), and the twin's self-test pins
  both (#1143).

- **What that card's own red was, as far as the run's public record reaches.** Run 48674555639 failed
  its `Verify (PowerShell)` step twice (job `149611962806`, step 898 s; job `149653852257`, step
  1043 s), and no public
  surface names the sub-step: the job log needs an account (`GET
  /actions/jobs/149653852257/logs` answers 403 without one, the artifact zip 401, and the job page
  says "Sign in to view logs"). What the record does say bounds it. The artifact each attempt uploaded
  carries `artifacts/perf.json`, which only the startup-budget step writes, so `tools`, `build`,
  `provider runtime assets`, `publish` and `startup budget` all passed (floor 84 ms against that leg's
  350 ms budget; written at 23:53Z and 01:16Z). From that point the two attempts ran 470 s and 547 s,
  against the 628 s and 618 s the twin's green legs of the same week needed. The bash shard beside them
  spent about two minutes on everything after its test passes (`artifacts/verify-timing/`, 23:55Z to
  23:57Z of the same run), which puts both reds in the twin's post-test block — `install script
  (fixture release)` or one of the three packaging roundtrips, the two that restore from a source
  (`tool` and `contract package roundtrip`) being the ones that fail without naming a test. Nothing in
  the run names a failing test either: the check run carries only "Process completed with exit code 1."
  and the NETSDK1236 bundle warning green twins carry too, and the card's body carries no failing-test
  line, which `scripts/nightly-issue.sh` writes whenever the job log has one. Which of the four steps
  it was, only the job log says — and from the next red the twin's own annotation does (#1143).

- **The maintainer's job log, quoted under `## Evidence` in the card, names the step the run's public
  record could not.** It was `tool package roundtrip`, failing on a `unzip` the Windows runner does
  not have; the entry below is that fix (#1143).

- **The red was a missing `unzip`, not a package without metadata, and the gate reads the archive
  with what the runner has.** The maintainer's `gh run view --job 149653852257 --log` shows
  `check-package-metadata: unzip is required to read a package; install it (Git Bash ships it)` one
  line after `Successfully created package …feed/lunate.0.9.0.nupkg`, so the package was fine and the
  reader was missing — and the throw that followed reported the archive nothing had opened as
  "does not carry the package metadata a feed page needs". `scripts/package-metadata.ps1` now reads
  the `.nupkg` with `[System.IO.Compression.ZipFile]` and hands the unpacked package to
  `scripts/check-package-metadata.sh`, which still owns the one definition of complete metadata; the
  script's own read — the bash gate, `release.yml`, `pack-dry-run.sh` — tries `unzip`, then bsdtar's
  `tar -xf`, then Python 3's `zipfile` (#1147's fix, merged here), and a package no reader could open
  names the readers it tried. An archive that cannot be read therefore says so — the package, not its
  metadata, is the problem — and the metadata throw is only reachable once a read succeeded. The
  twin's self-test writes
  real package fixtures with the same API and asserts that a complete package passes, a declared
  readme that is not packed is named as metadata, and an unreadable archive is a read failure that
  never reads as bad metadata; `check-package-metadata.sh --self-test` gains the unreadable archive
  case beside its incomplete ones (#1143).

- **This card restores an existing requirement instead of changing one, so it carries no OpenSpec
  change.** The behaviour it repairs is the `Windows verification twin`
  (`openspec/specs/ci-pipeline/spec.md:153-159`), which requires `scripts/verify.ps1` to run on the
  Windows runner and end in `verify: OK`; the package check it stopped in is the verify gate's local
  roundtrip under `Dotnet tool package` (`openspec/specs/distribution/spec.md:69`). Neither
  requirement is amended: the reader now uses an archive API the runner carries and a read failure
  names itself, while complete metadata still passes and incomplete metadata still fails, so the
  specs' scenarios are met unchanged and a delta would describe no new behaviour (#1144).

- **The package metadata check reads a packed `.nupkg` with the first zip reader the leg carries, so
  a missing `unzip` no longer reddens a packaging step whose package is complete.** The nightly's
  `verify (windows-latest, 1/4)` (run 48852427938) failed its `tool package roundtrip` step at
  attempt 1 and again in the rerun, and its PowerShell twin failed the same step on the same commit:
  `scripts/check-package-metadata.sh` required `unzip`, which the Windows runner's PowerShell-driven
  Git Bash does not see (#1143), and reported the absent reader as `is not a readable package
  archive` — broken metadata, not a missing tool. The check now tries `unzip`, then bsdtar
  (`tar -xf`, which reads zip on Windows and macOS and which both runners ship) and then Python 3's
  stdlib `zipfile` (already required by `scripts/verify.sh`), and a leg with no reader at all fails
  naming the three instead of blaming the package. The metadata rules are unchanged; the self-test
  gains a case that reads a complete package with a failing `unzip` first on `PATH` (#1147).

- **The PowerShell self-test hands the step a zero exit code when it is green, so a red
  `PowerShell test-runner self-tests` step on `main` stops filing a card.** Run 48894070291 failed
  that step on `19837b8c` at attempt 1 and again in the rerun, in 4-5 s, with `verify: PowerShell
  test-runner self-tests passed` as the last line of its script and one annotation -- the `::error::`
  its deliberately failing fixture pass exists to produce -- plus "Process completed with exit code
  1". No assertion failed: `scripts/check-package-metadata.sh` exits 1 for the incomplete package
  *because* the self-test asserts that it must, and a native command sets `$LASTEXITCODE` in the
  session, so it outlives the script; GitHub Actions' `pwsh` shell ends every step with
  `if ((Test-Path -LiteralPath variable:\LASTEXITCODE)) { exit $LASTEXITCODE }`
  ([actions/runner](https://github.com/actions/runner/blob/main/src/Runner.Worker/Handlers/ScriptHandlerHelpers.cs),
  `ScriptHandlerHelpers.cs`), so the green script's step exits 1 anyway. What #1144 added is the
  exposure: before it the self-test ran no native command (its fake runners go through
  `Start-Process`, which does not set `$LASTEXITCODE`), which is why the same step is green in the
  twin's earlier legs (runs 48513809220, 48619484558, 48873841687) and red in every leg since. The
  self-test now asserts the failing fixture left that exit code, then clears it before its pass line,
  so a green run leaves the wrapper zero; a real failure still reddens the step, because its throw
  happens first. Its `catch` also reports the assertion that failed as an `::error::` annotation, the way
  `report_failed_step` names a bash gate's step in `scripts/lib.sh`: this card's red was readable
  only as "exit code 1", and a step's log needs an account (#1149).

- **This card restores an existing requirement instead of changing one, so it carries no OpenSpec
  change.** The behaviour it repairs is the run path to the `Windows verification twin`
  ([ci-pipeline](openspec/specs/ci-pipeline/spec.md):153-160, `Windows twin green`), whose step
  never ran: the self-test step is the one before it in the same job, and a failed step skips the rest
  of the job, so the twin could not print `verify: OK` on any push, nightly or dispatch while this was
  red. Neither the requirement nor its scenario is amended -- the twin still runs `scripts/verify.ps1`
  and still has to end in `verify: OK`, the self-test still fails on a broken assertion, and only the
  shell exit code a green run leaves behind changes -- so a delta would describe no new behaviour
  (#1149).

- **The triage, for the reviewer.** The failing sub-step is the whole step (`run:
  ./scripts/verify-test-runner.tests.ps1`,
  [ci.yml](.github/workflows/ci.yml):700-702); the job's other steps are green in both attempts,
  and its step list puts the failure at 4-5 s against the 2-3 s the same step took on the same runner
  before `19837b8c`. The step's log needs an account (`GET /actions/jobs/…/logs` is 403 anonymously),
  so the failure was reproduced here instead, on pwsh 7.6.10, the step wrapped the way the runner
  wraps it -- `$ErrorActionPreference = 'stop'`, the script, `if ((Test-Path -LiteralPath
  variable:\LASTEXITCODE)) { exit $LASTEXITCODE }`. `19837b8c`'s self-test leaves that wrapper 1 with
  every assertion green and only the fixture's `::error::`, the card's log shape exactly; this branch's
  leaves it 0; and an assertion deliberately broken leaves it 1 plus the new `::error::` naming it.
  That also answers the card's conditional instruction, "if it is a runner flake, rerun the run": it is
  not a flake, so no rerun can make its case -- and the rerun it asks for was already spent as attempt
  2 before the card was filed, red on the same commit with the same annotations. Another GitHub rerun
  of run 48894070291 is not something this worktree can issue: the worker lane has no credentials, the
  job never runs for a pull request, and a rerun would push the same bytes through the deterministic
  mechanism above. The first run of the fixed step in CI is therefore the next push to `main`, which is
  where the job runs at all (#1149).

- **Observing the fixed step green before the merge: where it can come from.** The card's "if it is a
  runner flake, rerun the run" does not hold here -- it is not a flake, and its rerun was already spent
  as attempt 2 -- but if the fixed step is to be seen green on this head before merge, the only run that
  can show it is a manual dispatch of the workflow on this branch:
  `gh workflow run ci.yml --ref wt/issue-1149`. A dispatch is not a `pull_request` or a `merge_group`
  event, so `verify-powershell`'s condition ([ci.yml](.github/workflows/ci.yml):664) admits it, and
  the change's `scripts/**.ps1` paths make `changes.outputs.powershell` true. That is not a hole in
  the gate: the spec requires it ("A manual dispatch SHALL run the same matrix and the PowerShell
  twin", [ci-pipeline](openspec/specs/ci-pipeline/spec.md):26-32), and already treats a dispatch on
  a live head as legitimate ("A Windows leg on a pull request is not required but is not a failure to
  skip", [ci-pipeline](openspec/specs/ci-pipeline/spec.md):576-580). This worker lane
  cannot issue it: it has no GitHub token, and `gh` is unauthenticated here. Nothing weaker than a
  dispatch reaches that job -- a pull request, a `merge_group` and a branch push all skip it by design,
  which is the gate the spec requires ("A pull request does not require the Windows or macOS legs"),
  so this pull request itself cannot run the step it fixes (#1149).

- **The review's wording finding, taken.** The comment above the new assertion said the incomplete
  package making the check exit 1 "*is* the assertion"; the assertion that reads the metadata message
  is the one above it, and the new one reads the exit code that failure leaves in the session. The
  comment now says which is which
  ([verify-test-runner.tests.ps1](scripts/verify-test-runner.tests.ps1):231-241). No behaviour
  changes with it (#1149).

- **The rework: this fragment's last bullet carried no reference, and the platform shard refused it.**
  `ci-ok` went red on `1655eb77` in `platform`, not in the PowerShell leg: `changelog fragments` ran
  `tests/scripts/test_changelog_assemble.py`, whose two tree tests assemble the fragments this
  repository carries, and `scripts/changelog-assemble` requires every bullet to end with a
  pull-request reference (`changes/README.md`). The bullet above the fragment's final one ended in a
  link and "No behaviour changes with it." with no `(#1149)`, so both tests failed on one message:
  "changes/1150.md: a bullet does not end with a reference such as (#1150) or (#1150, #1235)". The
  reference is now on that bullet, and the fragment assembles. No script, workflow or product code
  changes with it (#1149).

- A failed edit costs a step it does not need to: a stale-read refusal now carries the current text
  around the target, numbered like `read` numbers lines, and a retry over exactly those lines applies
  without a re-read in between; a not-found refusal prints the closest region with its line numbers;
  and the indent tier applies to whitespace-significant files when the block is shifted by the same
  leading whitespace on every line, never when its internal indentation differs (#1153).

- Review rework: the stale excerpt is the block the edit selected — `start_line`'s narrowing included —
  so a stale, multiply-matching edit refuses with (and licenses) the match it would have touched, not
  the first place that happens to match; a stale edit that stays ambiguous lists every match, hands
  out no excerpt and asks for a re-read instead of showing one candidate's lines (#1153).

- The SWE-bench summary reports each arm's failed-edit rate — failed edit steps over edit steps —
  beside its step totals, read from the same event stream as the phase split, so the next run
  measures what the edit tool's refusals cost (#1153).

- **The card's third acceptance check — the failed-edit rate measured on the next run — is a
  maintainer step, per the maintainer decision on this card, and no rate is claimed here.** The
  number needs a measured run on the benchmark host: a container engine that can run the official
  `swebench` `linux/amd64` instance images, the official `swebench` evaluation package in the
  evaluating interpreter, an `OPENCODE_GO_API_KEY` with the quota the cap needs, and the hours the
  instances take. A worker session neither runs containers nor evals, so no rate is produced and no
  run data is committed. The report now prints failed edit steps over edit steps per arm beside its
  step totals, so that run reads the pair from the trajectories it already reads (#1153).

- The in-scope deliverable is that per-arm reporting with its tests; committed run data is out of
  scope by the same decision (#1153).

## [0.9.0] - 2026-12-05

### Added

- **A third Lunate arm on SWE-bench: the decision layer.** `eval/swebench/run.json` names a
  `decision` arm — a `main` chat model with a `decision` model advising it, `decisionLayer: "on"`
  and the note that explains it — so the configuration the numbers came from is committed data,
  not a command-line flag. The orchestrator turns that entry into the arm's `LUNATE_HOME`
  (`lunate-home/decision/settings.json` beside the run, copied into every instance run), whose
  `decisions` block runs routing and the approval gate in shadow — the two subjects its note
  declares, advice only — and forwards each model entry's credential variable by name, and starts
  no decision arm for mini-swe-agent, which has no decision layer. The run's one cap is US$2.00;
  reaching it stops the run and reports the spend and the limit stop (#859).

- **The SWE-bench summary measures all four numbers and cost per resolved instance.** Every
  instance row records resolved, spend, steps, `decisionSteps` and wall time in seconds, and every
  arm records `costPerResolvedUsd`; a decision model's call is a decision step, never an agent step,
  so the arms compare like for like. A decision arm's spend is the sum of the per-record prices the
  run stamped on its usage events — the main and decision models at their own rates — and one
  unpriced record makes the instance unpriced. `summary.md` shows wall time and cost per resolved
  instance beside the resolved count, spend and steps, and names a decision arm under both of its
  model ids in a `Decision model` column, so the rendered summary carries the arm's configuration
  and not only `summary.json` (#859).

- **`generate_image`, the image-generation tool.** A prompt in, an image out: the tool asks the
  profile named by `usages.image` for one image with the optional workspace `path` argument, keeps
  the bytes content-addressed in the session's own sidecar directory and attaches them to the
  conversation as the typed image part, so the transcript shows `[image <w>x<h>]` and never base64.
  With a path the same bytes are written into the workspace under the write tool's path rules and
  approval. The tool is offered only when the usage resolves, so an unset `usages.image` changes
  nothing (#1027).

- **The `image` usage.** `usages.image` gains the role ADR-0027 named but left unbuilt: its declared
  requirement is the model's image output, it is served on the `openai-chat` family only, and its
  calls are charged and recorded as usage `image` with their profile, provider and model, so `/cost`
  groups them under their own usage. No session schema change: schema 4's attribution usage is a
  free string (#1027).

- **A prose doc-search eval for `semantic_search`, and the Markdown indexing it needs.**
  `eval/doc-search/questions.json` fixes 25 questions whose answers are a requirement, a decision
  or a documented fact in `openspec/specs/`, `adr/` or `docs/`, each recording the expected file
  and section heading and phrased differently from that heading. `eval/doc-search/run.json` names
  the three arms as data — tool off, tool on, and tool on with an explicit `semantic_search`-first
  hint — on the budget model under one US$2.00 cap, with the two on arms binding the OpenRouter
  embeddings route the #1028 comparison used, and `scripts/eval/doc_search.py` runs every
  arm over every question with that arm's declared model passed as `--model`, so an ambient profile
  cannot change the comparison, and records the right file/section, steps, input and output tokens,
  spend and `semantic_search` call count per question and per arm, with the definition embedded in
  the summary. To make the comparison fair, the semantic index now chunks a `.md` file by ATX
  headings of level 1 to 3 — indented by up to three spaces, as Markdown allows, while four spaces
  make the line an indented code block — so a requirement keeps its `#### Scenario:` blocks, a
  section is never split, and a `#` line inside a fenced code block starts no section, because a
  fence closes only on a run of its own marker that is at least as long as the one that opened it
  and carries nothing after it, so a `` ```not-a-closer `` line stays content. A fence-like line
  indented four spaces opens no fence either, so a document's chunks still cover it whole, while a
  fence in a list item starts at that item's content column and a closing line may be outdented
  from it; two regression tests cover the top-level and the list case. Markdown also gets its own
  20,000-chunk budget beside the 2,000 for other files, so this repository's documentation is
  indexed whole instead of being cut off at the shared cap. The harness is tested with a fake
  Lunate binary; the three-arm run needs live credentials and lands under
  `eval/doc-search/runs/` with its results card (#1063).

- **A fourth doc-search arm, `tool-off-grep-hint`, so a hinted `semantic_search` win is
  attributable.** The prose eval's hinted arm was the only one that told the model to locate the
  answer first, so its lead over `tool-off` could have come from the instruction rather than the
  tool. `eval/doc-search/run.json` now names the control: `semantic_search` off, no prepared home,
  and a prompt hint to locate the relevant file with `grep`/`find` first. The harness's off/hint rule
  is now a rule about what the hint points at — a hint must name exactly one locator,
  `semantic_search` or `grep`/`find`; an off arm may carry a grep hint but not one that points at the
  tool it does not offer; a three-arm definition still loads unchanged — and every per-question row
  and arm report records the hint and the locator it names, so the per-question flips off →
  grep-hint → semantic-hint read from one summary (#1089).

- **Two framed SWE-bench arms, so the gap to mini-swe-agent can be read as the framing rather than
  the step limit.** `eval/swebench/run.json` now names three Lunate budget arms: `framed`, the
  budget model with a committed SWE-bench task template around the issue and the product's full
  tool set; `framed-minimal`, the same template with `--tools read,write,edit,bash`; and
  `off-fresh`, the old off arm's configuration unchanged, rerun on the fixed patch collector so the
  framed pair is read against a control from the same run. The template lives in
  `eval/swebench/framings/swebench-task-template.md`, whose comment names the mini-swe-agent 2.4.6
  SWE-bench template it is equivalent to, and the adapter gains `--framing` (the issue is
  substituted for the template's one placeholder; a template without it is refused before a
  container starts) and `--tools` (the arm's exact selection reaches Lunate's own flag inside the
  image). Every instance row and arm report records the `framing` and `tools` it ran with, and
  `summary.md` gains a column for each, so the comparison reads from one summary (#1094).

### Changed

- **The verify shards place whole test projects by recorded weight, and the process suite is its own
  project.** The Windows lane recorded 561 s, 900 s, 162 s and 467 s, with shard 2/4 at 43 % of the
  lane because it owned `Lunate.Coding.Tests` and five small projects. The shard scheduler now places
  one whole test project, both culture passes together, largest recorded weight first into the
  least-loaded shard, so every `lunate.slnx` test project is in exactly one shard. The process-bound
  Bash and Process tests moved into `Lunate.Coding.Process.Tests`, linked from their old source
  folders, so one shard no longer carries the whole slow Coding suite. On the recorded table the
  Ubuntu and Windows four-shard loads are 704 s, 960 s, 704 s and 704 s of 3072 s, a pole of 31.25 %
  (inside the third). The before/after is measured: the position partition's own `main` run
  (`46105412860`, commit 218aa75d) took 748 s, 887 s, 134 s and 480 s on the Windows verify step (a
  887 s pole; the issue's earlier record was 900 s), and the split's measurement run
  (`measure-timing-win-x64-*`, run 46114774702, commit 7fb6c096) took 715 s, 759 s, 517 s and 331 s, so
  the pole fell to 759 s (14.4 % below the same run's 887 s and 15.7 % below 900 s). The final table's
  `#primary` row moves the 480 s `Lunate.Extensibility.Testing.Tests` out of the 715 s shard into a
  shard of its own, while `Lunate.Coding.Tests` remains the measured 759 s shard; the 759 s split-run
  pole is the recorded reference for the final assignment. macOS keeps its two-shard cap and is
  measured as well:
  on the same machine the position partition's test phase took 172 s and 3627 s (its de-AT shard
  includes the sandbox's process-tree timeout, recorded as skew) and the weight partition 624 s and
  938 s, so its busiest shard fell from 3627 s to 938 s; the position partition's own CI run measured
  398 s and 913 s. The gate reports the recorded-weight comparison of 1536 s against 2216 s and the
  predicted wall pole of 960 s against 1070 s. The weights live in
  `scripts/verify-shard-weights.tsv`, including the `#primary` row for shard 1's non-test steps, and
  are refreshed from a run's own records through `scripts/shard-weights.sh` rather than estimated
  (#1043).

- **Every gate test path now leaves those records.** A pass that fails after its retry budget and each
  pass of the opt-in pooled runner used to exit without calling the per-project recorder; both now
  write their records before the leg exits, and `tests/scripts/test_verify_project_recording.py` pins
  those paths. `scripts/gate-tests.sh` keeps checking completeness, non-overlap, determinism, the
  `#primary` row, the longest-processing-time bound and the third at the Ubuntu and Windows shard
  count (#1043).

- **A failed per-project recording is a warning, never a red gate.** Recording is attempted on every
  gate run; if it fails, `scripts/verify.sh` prints the warning to the job log and the step summary,
  keeps the gate green because timings are telemetry rather than a product check, and the shard plan
  falls back to the last known weights in `scripts/verify-shard-weights.tsv` instead of the default
  weight. `tests/scripts/test_verify_project_recording.py` pins that path: both logs carry the
  warning, the pass still exits zero, the table is unchanged and the plan still uses its recorded
  rows (#1043).

- **Every CI job is bounded by a timeout, so a hung step can no longer hold a runner for six hours.**
  No job in `.github/workflows/ci.yml` set `timeout-minutes`, so a stuck test kept its runner — and
  the pull request behind it — for GitHub's default of 360 minutes; the `verify` shards were seen
  waiting over an hour on steps whose own wall time is 3–12 minutes. Each job now carries a number
  about three times its measured duration: the verify legs take theirs from the plan's matrix, 30
  minutes on Ubuntu (the #1045 shard's 12m19s), 45 on Windows and 120 on the bimodal macOS runner,
  with `verify-powershell` at 60, `perf` at 90, `platform` at 12 and a five-minute floor for the
  sub-minute jobs. A comment at the top of the file records every number with the runs it was
  measured from, so the next change to a job can move its timeout with it (#1049).

- **The SWE-bench sample is 50 Verified instances and the run names three arms as data.** The pinned
  subset is every 10th id in lexicographic order of the 500-instance Verified test split (indices 0,
  10, …, 490), recorded in `eval/swebench/instances.txt` with its rule, and `eval/swebench/run.json`
  names the three arms the numbers will come from: the budget model with `semantic_search` off, the
  same model with it on, and the mini-swe-agent budget baseline (no frontier arm). Each arm entry
  names its `tool`, `tier`, model id and credential variable, and a Lunate arm names
  `semanticSearch`; the on arm also names its embeddings model and that model's credential, from
  which the orchestrator generates a `LUNATE_HOME` whose `tools.extra` enables the tool and whose
  `usages.embeddings` binds the profile, while the off arm runs with no home at all. The definition
  loader refuses an unknown tool, a duplicate arm, an on arm without an embeddings model, a
  baseline whose model no Lunate arm runs, and a decision arm that names any tool but `lunate`
  (mini-swe-agent has no decision layer, so such an arm would be a baseline nothing can run). One
  run costs no more than the US$4.00 cap. The summary records each arm's own name and the
  `semantic_search` call count per instance and per arm —
  counted from `tool_call_start` events, never as a step — and an arm that mixes a chat model with
  an embeddings model is priced from the per-record prices its trajectory carries. The committed
  five-instance summary stays the record of the run that produced it, with that run's definition
  beside its evidence (#1052).

- **The verify shard weights are recorded per lane, and the Windows lane plans with its own rows.**
  `scripts/verify-shard-weights.tsv` held one measurement — the reference macOS run — and every lane
  partitioned from it, which is why the first push run carrying #1043 (`46242361928`, commit
  `903acb9d`) still missed the third on Windows: `796 / 227 / 676 / 590 s`, summed 2289 s, a 34.8 %
  pole where a third is 763 s. The run's own artifacts say what the shared table cannot: shard 1's
  `verify-timing-win-x64-1-of-4` record carries `primary: 575 s` of its 796 s (796 s wall time less
  221 s of tests), five times the table's 110 s, so the leg that pays the publish, the budgets and the
  roundtrips was planned as if it were nearly free and given ~221 s of test work on top. A weight row
  may now name the lane that measured it (`<project>@<rid>`, `#primary@<rid>`): a lane partitions from
  its own rows where the table has them and from the lane-agnostic ones otherwise, so the Windows
  shard 1 starts at its recorded 575 s, and the Ubuntu and macOS assignments stay byte-identical — the
  gate checks that too, by requiring a lane-scoped row to leave every other lane's plan unchanged. On
  the recorded table the Windows four-shard loads are 645 s, 646 s, 646 s and 644 s of 2581 s, a pole
  of 646 s (25.0 %) where a third is 860 s; the reference project rows with only the Windows pre-load
  planned 861 / 960 / 860 / 856 s of 3537 s, and the lane-agnostic rows still plan
  704 / 960 / 704 / 704 s of 3072 s. `scripts/shard-weights.sh weights --from` writes each recorded
  value into the scope of the lane its records name and refuses a directory whose records name two
  lanes, so refreshing one lane never moves another; `scripts/gate-tests.sh` now checks completeness,
  non-overlap, determinism, the `#primary` row, the third and the longest-processing-time bound for
  every lane the table records, on whichever OS leg runs it, and fails naming the lane; it also fails a
  lane-scoped row whose lane is malformed or that names no lane a verify leg runs (`@win/x64`,
  `@win-arm64`), where the shape-filtered lane reader used to skip the row and the gate passed it unread
  (#1064).

- **The Windows lane's project rows are its own recorded times, and the fold reads the path shape
  Windows wrote.** The run's `verify-timing-win-x64-<shard>-of-4-<pass>-projects.jsonl` artifacts
  record one wall time per project per culture pass;
  `scripts/shard-weights.sh weights --from` folds the slower of a project's two passes into a
  `<project>@win-x64` row. The Windows weights are not a scaled copy of the macOS ones — for example
  `Lunate.Extensibility.Testing.Tests` falls from 480 s to 47 s, `Lunate.Coding.Tests` from 300 s to
  295 s, `Lunate.Protocols.Tests` from 196 s to 187 s and `Lunate.Roslyn.Tests` from 119 s to 114 s,
  while `Lunate.Agent.Tests` rises from 22 s to 39 s and `Lunate.Extensibility.Compile.Tests` from
  29 s to 49 s — which is why the shared rows parked the 47 s project in a 227 s shard. The recorder
  that ran on Windows compared a backslash module path to a forward-slash root and wrote the dll's
  absolute path twice; `record` now folds the module path to forward slashes, and the fold maps that
  shape back to the `lunate.slnx` project, so a folded row is never a runner's absolute path and the
  next Windows refresh writes relative projects. The measured after numbers come from the first push
  or nightly run on `main` after this lands, quoted from its `verify-timing-win-x64-*` artifacts
  (#1064).

- **`perf` triage carries run 46380909002's reading, so a startup miss of that shape is read as the
  runner.** `CONTRIBUTING`'s perf triage now records #1069's red `perf (macos-latest)` — 376 ms fastest
  of 20 runs, a 467 ms median and a 405 ms first attempt against the 300 ms budget, on the head that
  chunks Markdown for `semantic_search` and touches nothing on the `--version` path, while the push ten
  minutes earlier passed the same job and the same published head floors at 136-139 ms locally — beside
  the two misses before it. The gate itself is unchanged: `scripts/perf.sh` still names only a failing
  measurement in the check run, and a breach still reddens the step (#1070).

- **The `perf (macos-latest)` startup gate measures the previous release beside the head and fails only
  on a relative regression.** The job downloads the newest published release's `osx-arm64` binary,
  measures it in the same job as the freshly published head in release → head → head → release order
  (3 warmups, 20 runs each; each binary's floor is the faster of its two measurements), and fails when
  the head's floor is more than 25 % slower than the release's (`PERF_MARGIN_PCT`). A busy runner moves
  both measurements, so the machine cancels and a red is a card against the startup path. The absolute
  300 ms budget is reported in the job summary and a notice annotation, with both floors and medians,
  and never fails the step; the failure annotation names both floors, both medians and the margin. The
  method and the margin are documented in `CONTRIBUTING`'s perf triage (#1078).

### Fixed

- **A session file that two appends reach at once is no longer corrupted.** A tool that records a
  usage during its call — `generate_image` charges its run as usage `image` — appends that record
  while the run appends the message the call produced. Both appends read the file's end at the same
  moment, so the second line landed on top of the first one's head and the session no longer loaded:
  that is what failed `verify (macos-latest, 2/2)` in run 46122054216. The append is one critical
  section now (entry id, parent, line and in-memory entry), so a session has one writer inside the
  process as well as across processes (#1051).

- **The SWE-bench adapter forwards the prepared home's credentials.** `scripts/eval/swebench.py`
  forwarded only the chat model's credential, so a `--lunate-home` that binds `usages.embeddings` could
  not resolve its own provider inside the container: the optional tool was not offered at all, and the
  "tool on" arm silently measured the "tool off" arm. Every `env:` reference the home names is
  forwarded too, and a reference to an unset variable stops the run instead of dropping the tool.
  This restores the existing `benchmark-harness` requirement whose scenario "A prepared home makes
  the tool-on arm reproducible" needs the home's own provider to resolve inside the container, so
  the change adds no capability or spec delta (#1055).

- **A committed run summary names its evidence by its place in the repository, never by the run
  host's path.** `workDir` was written as an absolute path whenever the run happened outside the
  repository — the usual case, since the harness needs Docker and a live credential — so a committed
  summary carried the maintainer's home directory. A row now names the committed run tree
  (`eval/swebench/runs/<run-id>/…`), which is exactly what the evidence check reads (#1055).

- **The committed #1028 comparison records the tool's call count.** Every instance row and arm in
  `eval/swebench/summary.json` now records `semanticSearchCalls` — zero in every row — and the
  rendered summary shows the per-arm count beside the arm's resolved count, spend and steps. Wall
  time is recorded as unknown because the per-instance `run.json` records were not retained (#1055).

- **The gate self-tests run on macOS again, so a partition that is right no longer reddens a push to
  `main`.** `scripts/gate-tests.sh` looped over the shard indices with `seq`, which the macOS runner's
  `/usr/bin` does not ship (it is GNU coreutils): a `for i in $(seq 1 n)` whose command is missing
  iterates zero times instead of failing, so the check that every culture pass is partitioned
  collected an empty union and `set -o pipefail` turned that into the exit 1 that failed
  `verify (macos-latest, 1/2)`'s `Gate self-tests` twice in a row in run 46242361928, while the
  Ubuntu and Windows legs — where `seq` exists — passed the same script. Every index loop now goes
  through `shard_indices`, an arithmetic loop that needs no external command, and a self-check puts
  an unusable `seq` first in `PATH` and requires the loop to still print `1 2 3 4`, so a shard check
  that grows a tool dependency again fails by name on every leg, not only on macOS. This restores
  the existing `ci-pipeline` requirement that the partition checks hold on every platform, so the
  change adds no capability or spec delta (#1057).

- **A red `Gate self-tests` step now names the check that failed, where a session without an account
  can read it.** A red leg on `main` is triaged from the run's check run, not from its log — the job
  page of a public run answers "Sign in to view logs", while GitHub keeps every `::error::` line in
  the check run's annotations, which the API returns anonymously. `scripts/gate-tests.sh` printed its
  thirty-eight check names, and the failing one, into the log alone, so the red
  `verify (macos-latest, 1/2)` of run 46251147648 carried nothing but "Process completed with exit
  code 1" and could not be triaged. Every failure now goes through one `gate_fail`, which writes the
  check's own sentence to stderr and to `report_gate_failure` in `scripts/lib.sh` — the annotation
  plus the step summary — as `scripts/verify.sh` and `scripts/perf.sh` already do for their own
  steps. The recorder self-tests' output was discarded, so their failure said only that they failed;
  it is printed now and its `self-test: FAIL` line becomes the annotation. A check announces itself
  before it runs, so a failure that reaches no report at all — a command dying under `set -e`, a
  runner that kills the step — still names the check it died in, and the retry wrapper names the
  status the first attempt actually exited with instead of the `0` an untaken `if` leaves behind. A
  check that fails once and passes on the retry ends the step green, so its name was in the step
  summary and the log alone; it is a `::warning::` annotation now (`report_gate_flake` in
  `scripts/lib.sh`), which is what tells an account-less reader whether a red leg was a one-off flake
  and which check flaked (#1059).

- **The `shard-weights.sh` self-test passes on the macOS runner again, so the macOS gate no longer
  reddens on a recorder that recorded correctly.** The runner's `TMPDIR` ends with a slash
  (`/var/folders/.../T/`), so the self-test's `mktemp -d` handed back `.../T//lunate-...` while the
  recorder stripped `root="${PWD}/"`, which bash normalizes to single slashes: every project was
  written as an absolute path instead of the project it names, six assertions failed, and
  `verify (macos-latest, 1/2)`'s `Gate self-tests` stayed red in run 46251147648 and again in the
  nightly. The self-test normalizes the temp directory, the recorder compares its root and the module
  path with slash runs collapsed, and a self-test case and a platform test pin both (#1059).

- **The pinned on arm no longer names an embeddings credential no run environment holds.** Its embeddings run
  through OpenRouter (`openrouter/openai/text-embedding-3-small`, `OPENROUTER_API_KEY`) — the route the #1028
  comparison used, so the two runs stay comparable — instead of a Google key the harness would stop on, because
  it builds the arm's home from the repository's own provider presets (#860).

- **A SWE-bench run with an arm short of its sample now fails instead of exiting 0.** `#860`'s
  `fifty-instance-off-baseline` run stopped its baseline arm after one instance — an empty patch
  whose `instance_cost` was unpriced — and still exited 0 with `{"resolved": 0, "total": 1,
  "spendUsd": null}` as if it had produced a comparison. The orchestrator now records every arm's
  own attempt count (`attempted` and `sampleSize`) and its `failed`/`shortfall`; when any arm
  attempted fewer instances than the selected sample it exits 1 and `summary.json`/`summary.md`
  record the run as failed and name the short arms, so one short arm can never leave a green run
  behind. `baseline_counts()` also aggregates every per-instance `*.<run-id>.json` an arm wrote
  rather than reading the latest one, because mini-swe-agent runs one instance per invocation and
  each of those reports says `dataset_instances: 1`; it selects them by the arm's exact run id, so a
  prefix-related arm (`baseline-budget` beside `baseline-budget-plus`) is never counted (#1068).

- **A CI-failure card asks its worker only for what a worker can do.** The reporter's standing paragraph
  ended on "If it is a runner flake, rerun the run and comment what you saw instead of opening a second
  card", which a sandboxed worker can neither do — it has no GitHub credentials — so cards parked on a
  person (#1069, #1064). `scripts/nightly-issue.sh` now keeps `Triage the failing step.` in the prose and
  writes the rerun-and-comment instruction under its own `## Maintainer steps` heading after it, and the
  reporter's self-test asserts the heading and that the instruction is not in the prose above it (#1073).

- **A red `main` run is rerun once before its card is filed, so a runner flake no longer becomes a
  task.** #889 delivered the filing but not the rerun before it: `perf (macos-latest)` went red in run
  46380909002 on `52ebe30734` at 376 ms on a busy pool — a measurement the same job had passed on a
  retry in the run before — and it was filed as #1069. The reporter now files nothing at a red run's
  first attempt: it names the red jobs in the run summary and fails, and
  `.github/workflows/ci-flake-retry.yml` reruns the run's failed jobs once when it completes. The card
  is filed at the rerun, for a leg that is red again, and its body names both attempts (the first red
  and the rerun); a leg the rerun cleared files no card and comments what happened at both attempts on
  the card that is already open for it. The jobs document is read with `filter=all` so both attempts
  are in it, and `scripts/ci-issue-triage` gained `--attempt`, `--flake-json` (the capacity decision's
  complement) and `--flaked-json`. The capacity retry keeps its own behaviour — a run whose red jobs
  never acquired a runner is still retried once and never filed — and the two decisions are disjoint,
  so one run is retried at most once. The card's prose says the run was already rerun once before it was
  filed, and the person-only rerun instruction keeps its own `## Maintainer steps` section (#1073).
  `scripts/nightly-issue-test.sh` and `tests/scripts/test_ci_flake_retry.py` cover the flake that passes,
  the flake that persists and the capacity path (#1072).

- **The SWE-bench baseline arm runs its whole sample again, priced as the provider it actually
  calls.** `#1068` made a short arm fail the run, but the arm still attempted one instance of fifty:
  every instance aborted at its first model call with `Cost must be > 0.0, got 0.0, perhaps it's not
  registered?`, because the pinned run named the model `openai/deepseek-v4.1-flash` against the
  OpenCode Go endpoint and a current LiteLLM bills a provider-stated `usage.cost` before the price
  map — and OpenCode Go's `usage.cost` is the prepaid-plan charge, 0 inside the plan — so the price
  registry was never consulted. The pinned definition now runs the baseline as
  `opencode_go/deepseek-v4.1-flash`, the provider LiteLLM bills from the price map, and
  `eval/swebench/litellm-models.json` prices that alias at the same per-token rate the Lunate arms'
  catalog charges (0.15 / 0.60 / 0.003 per million input / output / cache-read tokens), so each
  instance has a positive cost and the three arms' spend stays comparable. The arm also forwards
  `OPENCODE_GO_API_KEY`, the variable that provider reads, and the runner's container engine
  (`--docker`) as `MSWEA_DOCKER_EXECUTABLE`, because mini-swe-agent drives the container through the
  `docker` CLI itself; `eval/README.md` states the `docker`→`podman` shim a mini-swe-agent that
  ignores that variable still needs. Tests bind the command's alias to its registry price and to the
  Lunate arms' rate, and keep the aggregation and short-arm failure together — a priced arm's own
  per-instance reports total the sample, a zero-priced one stops the arm and fails the run (#1076).

- **`-p --json` now reports startup warnings in the stream.** A warning print mode raises while it
  composes a run — before the first event — reached stderr only, so an adapter that keeps the
  `--json` stdout as its trajectory recorded nothing about it: #1079's `semantic_search` arm ran three
  times and 70+ sessions with `tools.extra` naming a tool whose embeddings profile could not bind, and
  nothing said so. With `--json`, every such warning is now the `lunate: …` stderr line and one
  `{"type":"warning","message":"…"}` line in the stream, written before `run_started`. It is a host
  notice, not a run event (no `runId`, not an extension-subscribable kind), so the closed `AgentEvent`
  set and its wire vocabulary are unchanged; a warning whose event is already in the stream (a retry,
  a reached limit) stays a stderr line only. `docs/json-events.md` and `docs/print.md` document the
  line (#1080).

- **A tool named explicitly in `tools.extra` that cannot be offered now fails the startup instead of
  disappearing.** `tools.extra` (and `LUNATE_EXTRA_TOOLS` / `--extra-tools`) is a request, and a
  request that cannot be honoured is an error: `semantic_search` without a bindable
  `usages.embeddings` profile exits 2 with the embeddings-profile message on stderr (and, with
  `--json`, in the stream) before any model request, instead of the run continuing with the tool
  silently dropped. The interactive session refuses the same startup: the message is an error
  notice, no session composes and the process exits 2, rather than a session running without the
  tool. An ACP `session/new` fails with it rather than serving a session whose tool set is reduced.
  A bindable profile still offers the tool and warns about nothing (#1080).

- **The semantic-search benchmark arms now actually run with semantic_search.** A generated "on"
  home derives every provider family URL from the repository preset, including `baseUrls.openai-chat`,
  and carries a user `models.json` overlay for OpenRouter's embeddings route that the embedded catalog
  does not list. The adapter copies that optional catalog beside the settings and provider store into
  each instance's `LUNATE_HOME`, which it previously did not do. Both the doc-search and SWE-bench
  harnesses now run three preflight probes before sample spend: the home binds (the startup does
  not refuse it), `semantic_search` is in the first session's composed tool list, and one real search in
  the first repo returns at least one hit. A missing tool, a search `HTTP 400` or an empty result
  stops the run with that call's own error instead of recording a plausible "on" number for a tool
  that never worked (#1083). The tool-list and real-search probes pass no tool-selection flag: a
  launch `--extra-tools` replaces the prepared home's `tools.extra` list, so forcing the tool there
  would report it as offered even when the home does not enable it. Both probes now observe the
  home's own composition — the same tool set the sample runs with — and a home that binds embeddings
  but never enables the tool fails the preflight before the first question or instance (#1083).

- **The preflights name the failure an un-bindable on arm now hits.** `#1082` made an enabled
  optional tool whose usage cannot bind refuse the startup (`semantic_search is enabled in
  'tools.extra' but ...`, exit 2) instead of dropping it with a warning. Both harnesses recognise that
  refusal in the binding probe — its line, or the nonzero exit that carries it — and stop the run with
  the product's own words, naming the arm (#1083).

- **`semantic_search` answers on a workspace with an oversized chunk instead of failing every query.**
  The index now caps each chunk at the resolved embedding model's input token limit (the catalog's
  context window, lowered by the profile's `contextWindow`), splits an over-limit line chunk or
  Markdown section before sending, and records the limit in its cache so a changed model or limit
  rebuilds it. A provider 400 that names the input length is retried in halves, a chunk that still
  cannot be embedded is reported as `skipped: <path>:<start>-<end>  <reason>` while the other chunks
  are searched, and a search-level embeddings failure names the model and the profile with the
  provider's response-body message and the next step instead of `HTTP 400 (: )` (#1084).

- **The channel-manifest guard survives one lost answer from the release host.** The push to `main` at
  `a79e5dec` (run 46502416455) was red in `platform` at its "channel manifests" step, which failed in one
  second: the step's only non-deterministic work is one read of the newest published release's
  `SHA256SUMS`, and nothing it compares had moved — `packaging/**` was unchanged from the green push 63
  minutes earlier and the release was `v0.8.0` from 2026-11-26 — so the host's answer, not the manifests,
  was the failure. `scripts/published_release.py` now retries an answer that says nothing about the
  release — a dropped connection, a timeout, a truncated body, HTTP 408/425/429 or 5xx — within a bounded
  budget of four attempts with 2/4/8 s waits, writing one line per retry to stderr, and raises the
  unchanged `ReleaseUnavailable` (naming the URL, the attempts and the last error) once the budget is
  spent. HTTP 404/410 still means "this tag attached no assets" and is stepped back from on its first
  answer, a malformed `SHA256SUMS` and any other 4xx still fail at once, so a drifted manifest or a real
  outage stays red. `scripts/check-channel-manifests.py` and `scripts/docs-sync --check` both read through
  that one function, so neither gate step can be reddened by a single blip (#1085).

- **The doc-search preflight survives one transient embeddings transport failure.** The on arm's
  real-search probe now retries once after a two-second backoff when the failed attempt never reached
  the embeddings endpoint (`An error occurred while sending the request.`, a dropped or refused
  connection, a name-resolution or TLS handshake failure, a client timeout), writes every attempt's
  trajectory and log plus a `search-attempts.json` record under the preflight directory, and names
  the failed attempt of the two and its own output. A startup refusal, a provider or model rejection,
  an input-length or chunk-limit `HTTP 400`, a missing tool, a probe with no call and an empty result
  still stop the run at once, so a configuration defect is not retried (#1090, #1087).

- **The SWE-bench patch collector runs on the images' Python 3.8.** The collector the adapter writes
  into an instance now defers its annotations with `from __future__ import annotations`, so
  `subprocess.CompletedProcess[bytes]` is not evaluated at definition time and the collector no longer
  raises `TypeError: 'type' object is not subscriptable` before it reads `/testbed`. The container
  script keeps the collector's exit code and output in `collector-exit-code` and `collector.log`, and a
  nonzero collector exit is recorded as `patch collector failed` with its traceback on the instance
  row and in the committed summary instead of `empty patch`; the instance is not completed, gets an
  empty prediction, and is not sent to the official evaluation, so a harness bug cannot be read as a
  model result. A test parses the collector as Python 3.8 syntax and enforces the deferred-annotation
  form, and the CI gate installs a Python 3.8 and executes the collector with it, so the next
  annotation the images cannot evaluate is caught before a fifty-instance run (#1091).

- **The doc-search "not retried" tests count only the harness's own backoff.** The five tests
  patched `doc_search.time.sleep`, and `time` is one module object shared with the standard
  library's `subprocess.run(timeout=...)` polling loop, so on a loaded runner a subprocess wait's
  poll sleeps were counted as retries and the "not retried" tests failed at random. A
  `counting_sleep()` helper replaces the `time` module on `doc_search` alone, so only the harness's
  own backoff is counted and the retry/no-retry assertions are unchanged; a test of its own holds
  the seam, a real `time.sleep` inside the helper records no backoff (#1098, #1097).

## [0.8.0] - 2026-11-26

### Added

- **A backend seam for `web_search`.** DuckDuckGo stays the zero-config default, and the
  user-scoped `tools.webSearch` setting selects a self-hosted SearXNG instance, Brave or Tavily;
  each API backend's credential is a `auth:`/`env:`/`helper:` reference resolved when the approved
  call is sent, never a literal key, and an `env:` name it resolves is stripped from tool child
  processes. The tool contract, the `Execute` approval tier and the result bytes are the same for
  every backend, and tests drive all four from recorded fixtures (#1034).

- **The two-layer web search decision.** [ADR-0046](adr/0046-web-search-layers.md) records the
  maintainer decision on #1024: the local tool with a backend seam, provider-native search as a
  separate layer, and the approval trade-off between them (#1034).

- **`semantic_search`, the embeddings-backed repo search.** An optional tool beside `grep`, `find`
  and `ls`, off by default and enabled the same way (`tools.extra`, `LUNATE_EXTRA_TOOLS`,
  `--extra-tools`). A search embeds the query with the profile named by `usages.embeddings` and
  returns the best-matching workspace regions ranked by similarity, each with its path, its line
  range and a snippet. The tool is offered only when an embeddings profile actually resolves;
  otherwise the run prints one notice naming `usages.embeddings` (#1028).

- **The `embeddings` usage.** `usages.embeddings` gains the role ADR-0027 named but left unbuilt:
  it requires the model's `embeddings` API on an `openai-chat` family, and its calls are charged and
  recorded as usage `embeddings`, so `/cost` groups them under their own usage. No session schema
  change: schema 4's attribution usage is a free string (#1028).

- **A rebuildable search index.** The index is a chunk-and-vector cache under
  `~/.lunate/cache/semantic-index/`, keyed by workspace and model, honouring the same `.gitignore`
  walk as the other search tools. It is never written into the workspace or a session, and deleting
  it costs only the time to embed the workspace again (#1028).

- **A tool-on/tool-off arm for the SWE-bench harness.** `scripts/eval/swebench.py` and the
  orchestrator accept `--lunate-home <dir>`, which copies exactly `settings.json` and
  `providers.json` into the run's `LUNATE_HOME` so one prepared home enables the tool and binds the
  usage; credentials stay environment-only, and each arm's `summary.json` records its steps, tokens
  and resolve count (#1028).

- **Provider-native web search behind an explicit opt-in.** The user-scoped
  `tools.nativeSearch` boolean turns on the second search layer from ADR-0046: when the chat model
  declares the `web_search` capability feature, the request carries MEAI's `HostedWebSearchTool`
  instead of declaring the local `web_search` tool. The search then runs inside the chat call, so it
  is billed and attributed to that call — no new usage, cost lane or session entry. Without the
  opt-in, or with a model that does not declare the feature, the local tool is offered exactly as
  before; `--tools` still governs whether either layer is declared (#1030).

### Changed

- **Vision is its own usage.** The image fallback now binds `usages.vision` instead of the `fast`
  usage, so a text-only chat model with an image is described by the configured vision profile and
  the call attributes as usage `vision`; an unset or non-vision `vision` profile leaves the existing
  image refusal unchanged, and a `fast` profile no longer implies vision. The settings reference
  gains the key, and the transcript announces the description with the dedicated `ImageDescribed`
  event, naming the placeholder, description, profile and model, instead of reusing
  `SteeringInjected` (#1025).

- **The `image_described` event kind.** `--json` and the remote wire gain the kind, and the new
  event case moves the extension contract to 1.19.0 with its author note; no session schema bump is
  needed (#1025).

- **A red test step is triaged against the legs that ran the same commit, not by editing the test it
  named.** [CONTRIBUTING](CONTRIBUTING.md) said how a failing step reports the tests it failed on
  (#948) and how a `perf` budget miss is read, but not how a red test step is read.
  `verify (ubuntu-latest, 4/4)` of run 45147690490 failed on
  `Lunate.Extensibility.Remote.Tests.RemoteExtensionTests.A_cancelled_hook_call_sends_a_cancel_request_to_the_child`
  while `verify (windows-latest, 4/4)` — the same test projects, the same shard through the
  same script under Git Bash — was green in the same run, the Ubuntu leg of the previous push run was
  green on the same suite, and the push's own diff (`fa61cfb1`, the `web_search` classification) sits
  in `Lunate.Coding` projects that shard 2 owns. The test passed all 94 local runs at that head, 48 of
  them six at a time under load. The paragraph now names the comparison, why the gate's own retry is
  already spent when a step ends red, and the split between a machine-side red (a rerun of the run)
  and one that comes back on the tree (a card of its own) (#1032).

- **A `perf` budget miss on the retry is read against the machine, not as a regression.**
  [CONTRIBUTING](CONTRIBUTING.md) already triaged a `perf` budget miss against the same job's most
  recent push run on `main`, but ADR 0005's "two consecutive misses" wording — and `scripts/perf.sh`'s
  own comment beside it — read as though the noise policy's retry separated a regression from noise.
  Both attempts are measured on the same runner inside the same job, so a runner that is slow for the
  length of a job misses both: run 45779536055's `perf (macos-latest)` (#1037) missed at 362 ms and
  again at 305 ms, five milliseconds over the 300 ms budget, with a 394 ms median, while the same head
  floors at 129-180 ms in a local `osx-arm64` publish of the release shape and the push 72 minutes
  earlier was green on the same job. The paragraph and the script's comments now say that the machine
  check comes first, and that only a floor still over the budget once the machine is out of the picture
  is a card against the startup path (#1037).

- **A `perf` red's machine check is run as a local publish when the run's own numbers are not
  readable.** [CONTRIBUTING](CONTRIBUTING.md) sent the triage to the same job's most recent push
  run, but only a failed leg's floor reaches the check run's annotations: `scripts/perf.sh` writes a
  green leg's measurement to its job log, which needs a session. The paragraph now names the local
  `osx-arm64` publish a session without an account reads the machine from instead, and records the
  run it was read on: run 45795920557's `perf (macos-latest)` missed at 386 ms, then at 350 ms on the
  noise policy's retry with a 430 ms median, against the 300 ms budget — on a head that changes prose
  and `perf.sh` comments only and floors at 132-133 ms locally, with the job's two earlier misses in
  the same four days at 386/343 and 362/305 ms (#1039).

### Fixed

- `web_search` now reports a blocked or rate-limited DuckDuckGo endpoint as an error naming the endpoint, instead of returning the no-results text, while a genuine empty result keeps that text (#1026).

## [0.7.0] - 2026-11-23

### Added

- Session search: `lunate sessions search <query> [--json]` scans the session store linearly — no
  index, no cache — bounded to the 200 most recently written session files, 8 MiB of message text
  and 20 matches, and every run prints that bound and whether it stopped there; with `--json` the
  rows stay one JSON array on stdout and that summary goes to stderr. Each result carries
  the session id, the turn's timestamp, the session's `cwd`, the text around the hit, the entry id
  and the session file path; it matches user and assistant turns only, skips a malformed line —
  invalid JSON or a message payload that does not parse — and reports how many it skipped, and exits
  0 when nothing matches. The interactive session picker
  (`/resume`, `--resume`) has the same search as a field, and confirming a hit resumes that session
  at the matching turn so the conversation continues from there
  ([Command reference](docs/cli.md#find-a-past-session)) (#999).

- **A remote extension observes a turn, end to end.** Protocol version 3 projects the session's
  event stream to an out-of-process extension as `event/<kind>` notifications carrying the same JSON
  line `--json` writes, the catalog's `costUsd` on `usage_updated` included, since the host prices
  the record with the same estimate the print stream uses; the `initialize` handshake negotiates the
  manifest's `events` watch list against the kinds the child accepts, and only the declared kinds it
  accepts are sent, never awaited. Each started child gets one bounded pump, so a slow child loses
  its oldest events — counted, warned once — instead of delaying the run, and an event over the
  wire's line cap is dropped rather than breaking the wire. A version-2 child still loads and is
  refused by name only when the manifest declares `events`; an observer-only remote extension now
  starts at session start. The `--json` projection moved into the wire package with `--json`
  delegating to it, so there is one event model, the out-of-process host's lazy-start rule names the
  `events` session start as its one exception, and the node reference extension speaks protocol 3,
  records what it observes and proves a real turn in its fitness test. Implements the wire half of
  [ADR-0040](adr/0040-hook-based-extensibility-on-observables.md) (#1013).

- **Project memory in `LUNATE.md`.** Lunate reads a `LUNATE.md` at the repository root — the
  worktree root for a linked worktree — into the system prompt after the `AGENTS.md` chain, so the
  rules come first and a note never outranks them. The model appends one fact at a time with the new
  `remember` tool, which adds a Markdown bullet, keeps the file's own line endings and byte-order
  mark, and leaves every existing byte alone; it takes no path, so it never writes global state. The
  file is capped at 8,000 characters: a longer file is read up to the cap with an omission marker,
  and an append that would pass it is refused without changing the file (#1018).

### Changed

- **The red `verify (macos-latest, 2/2)` of the `main` push run `45027673116` was a runner that could
  not reach GitHub, and this pull request records the triage instead of a second change.** Its
  `Checkout` step reported three fetch attempts, each ending `unable to access
  'https://github.com/lunate-agent/lunate/': Failed to connect to github.com port 443 after 75012 ms`
  with exit code `128`, so the leg stopped at step two and every step after it was skipped. The commit
  `137d2790` changes nothing but `changes/1007.md`, the macOS sibling `verify (macos-latest, 1/2)` and
  the Ubuntu, Windows and PowerShell legs of that run were green, the leg's own annotations carry
  GitHub's macOS arm64 capacity notice, and `verify (macos-latest, 2/2)` is green again — `Checkout`
  included — on `main` in run `45075955421`. No file in the tree decides whether a runner reaches
  github.com, and `ci-capacity-retry.yml` retries only a leg GitHub never gave a runner, so the
  remedy is a rerun of the red run (#1009).

- **A `perf (macos-latest)` budget miss is triaged against the machine, not by re-reading the number.**
  [CONTRIBUTING](CONTRIBUTING.md) named how the startup step reports the measurement it failed on
  (floor, median, budget, and the first attempt's floor after a retry) but not how that measurement is
  read, so a red push on the shared macOS runner still costs a session of log archaeology. It now names
  the check — the same job's most recent push run on `main`, which measured the startup path at another
  moment, because interference only ever adds time — and the remedy: a rerun. Run 45053133975 read
  386 ms on its first attempt and 343 ms on the retry with a 467 ms median against the 300 ms budget,
  while the pushes either side of it measured under budget on the same runner class and `main`'s head
  floors at 143 ms in a local `osx-arm64` publish of the release shape, which
  [S-9](docs/dev/spikes/S-9/report.md) records at 139-177 ms: a starved runner, not a startup path that
  changed (#1017).

## [0.6.0] - 2026-11-22

### Added

- **Extensions can watch a session without being able to change it.** `IExtensionContext.Events` is
  an `IObservable<AgentEvent>` (BCL only, no reactive package) that carries every run, every child
  run and every extension event through one session-scoped subscription; each subscriber has its own
  bounded queue and pump, so a slow observer loses its oldest events — counted, warned once and shown
  by `/extensions` — instead of delaying the run, and a throw from `OnNext` drops only that
  subscription. The manifest gains the `events` watch list (mirrored by `#:event` for single-file
  extensions), shown by `/extensions` and in the trust question as information; the intercepting hook
  catalogue, its ordering and its failure policies are unchanged, and the contract moves to
  `1.18.0`. Implements [ADR-0040](adr/0040-hook-based-extensibility-on-observables.md); the
  out-of-process projection (protocol version 3) is its own follow-up card (#983).

- **Every frontend publishes to the stream, ACP included.** Interactive sessions, `-p`/`--json` print
  runs and an ACP serve (`lunate --acp`) all feed the same extension stream, so an observer is written
  once: the ACP prompt loop offers every event it receives to the composed host before its own
  protocol filtering, so child-run events and lifecycle markers reach the subscription even though
  `session/update` never carries them (#983).

- The `todo` tool keeps one short, replaceable plan per session: each item is `pending`, `in_progress` or `done`, the live area shows it in at most five lines, and `--json` emits one `todo_updated` event with the full list on every update. The list replays from the session's existing tool calls, so the session format is unchanged. The event is a new case in the contract's event unions, so the contract moves to `1.17.0`; the extension-author note is under that version in `docs/extensions/README.md` (#992).

- **`web_search` and `web_fetch` are core tools.** A plain install can now look up a library's
  current API, a changelog or an error message without an MCP server: `web_search` returns ranked
  title, URL and snippet results from DuckDuckGo's HTML endpoint with no API key, and `web_fetch`
  returns a page's readable text with its title and links as markdown. Both are `Execute` risk, so
  the interactive panel asks once per call, ACP asks its editor, and an unattended run declines them
  unless `--yolo` is set. Search stops at 5 results by default (max 10) and 8 KiB, fetch at 20 KiB,
  and a non-2xx response, a redirect loop or a timeout names the URL and the reason. No new NuGet
  package (#998).

- **A desktop notification when a long turn ends while the terminal is unfocused.** The `notify`
  setting or `--notify` flag enables it, `notifyMinSeconds` sets the duration threshold (10 seconds
  by default), and the notification carries the session title and the outcome. Delivery uses
  `osascript`, `notify-send` or a PowerShell notification through the Windows shell's notification
  area, which needs no registered application identity, and is best effort; a failing notification
  never changes the turn. Focus comes from the terminal's own xterm focus reports, so a terminal
  without them stays silent rather than guessing (#1008).

- **The bash family can run a command in the background.** `bash` with `background: true` returns a job id immediately, `bash_output` returns only the output written since the last read plus the job's state or exit code, and `bash_kill` stops the job and its whole process tree with the foreground path's children-first kill. Unread output is bounded with a truncation marker, the existing bash timeout still applies, and ending the session kills the jobs it still owns (#1010).

- **A budget-tier write-up says where Lunate's 50 steps go.** The analysis replays the five budget
  arm trajectories of `rerun-624-bosgame-2` and finds the ceiling is not tool errors: three of the
  four failures never edit source at all, spending 26–32 steps downloading and comparing upstream
  releases, the fourth fixes the bug at step 12 and spends the remaining 38 debugging a regression
  test it wrote itself, and the one success spends 26 of its 32 steps reading. It then assesses every
  mini-swe-agent design choice the card names and gives each step-cutting one its own proposal — a
  task-shaped benchmark prompt, a `submit` tool, a bash-only arm, a read-once ledger and offline runs
  — with its expected saving and risk; each is a follow-up card, so this pull request changes no
  behaviour ([docs/dev/eval/swebench-budget-tier-steps.md](docs/dev/eval/swebench-budget-tier-steps.md))
  (#995).

- **`lunate doctor` prints the facts a bug report needs.** One offline command reports the version, OS and architecture, install channel (`dotnet tool`, `self-contained`, `Homebrew` or `Scoop`), config and state paths with whether each exists, the resolved provider and model, credential presence — never a value — container-engine availability, terminal capabilities and the last update-check result. `--json` prints one pasteable object; a missing required path or an unreadable settings file exits 1, and the command never makes a network request (#997).

### Changed

- **A text-only chat model can use images through the configured vision profile.** When the chat
  model's capabilities say it cannot accept images and a `fast` profile's model can, that profile
  describes each image and the chat model receives the description next to the `[image WxH]`
  placeholder; the transcript names the description and profile. Without a vision-capable `fast`
  profile the existing refusal stands, and a failing vision profile fails the turn naming both
  errors instead of dropping the image (#1014).

- **Independent read-only tool calls run in parallel.** When one model turn returns several `read`,
  `grep`, `find`, `ls`, `web_search` or `web_fetch` calls, Lunate now runs their bodies concurrently
  under a fixed cap of four. Start and result events stay in call order with their own call ids,
  approvals remain per call, and a declined or failing call does not cancel its siblings. Writes,
  edits, `bash`, extension, MCP and Roslyn tools keep the serial path (#1011).

- **The decision model is its own package.** `DecisionRequest`, `DecisionQuestion` and its kinds, `DecisionAnswer`, `DecisionBox`, `DecisionResult`, `DecisionUsage` and the two seams `INativeDecisionClient` and `IAgentDecisionService` move to `Lunate.Decisions.Model`, with `PublicAPI` files and the contract pair's version. The engine — the chat adapter, builder, OpenTelemetry wrapper, parser and validator — stays in the unpacked `Lunate.Ai.Decisions`, which only `Lunate.Agent` ships; `Lunate.Extensibility.Abstractions` depends on the model package instead of packing the engine, so a contract consumer no longer sees the engine twice. The types keep the `Lunate.Ai.Decisions` namespace ([ADR-0045](adr/0045-decision-model-package.md), amending [ADR-0044](adr/0044-decision-model-ownership.md)) (#973).

- **An extension carries no copy of the decision model.** Extensions and the authoring template
  reference `Lunate.Decisions.Model` compile-only beside the contract pair, so an extension's output
  — and an installed extension package — no longer carries an assembly the host ignores, and a load
  no longer logs the ignored-copy warning for it (#973).

- Release artifacts: what the single-file publish's size and startup pay for is now measured per
  component and recorded in the distribution runbook — ReadyToRun is 2.7× the download and, on
  `osx-arm64`, about 100 ms of startup, while single-file compression buys 3.5% of the archive for
  about 720 ms on every launch, so `EnableCompressionInSingleFile` stays off with the numbers beside
  the decision ([ADR-0008](adr/0008-release-publish-flags.md)) (#993).

### Fixed

- **A red run no longer files a second card for the `ci-ok` aggregate.** The red-run reporter now skips
  the two jobs whose result is derived from the others' — the `ci-ok` aggregate and the reporter itself —
  when the run also holds a red job that ran, files no card for them, and names the skipped job with the
  run link in the run's own log; a run whose only red is the aggregate still files, because then nothing
  else speaks for the gate. Run 45013417456 filed "CI failed: ci-ok" beside the card for
  `verify-powershell (windows)`, which is all its failing step restated, and only on the runs where the
  aggregate's record happened to conclude before the reporter read the jobs; the card set no longer depends
  on that race (#1002).

- **The setup wizard survives a model listing that offers several APIs.** A listing entry that
  declares more than one API family is now read through its `recommended_api` when that names a
  supported family, and skipped otherwise, instead of failing the whole listing; the OpenCode Go
  Gemini entry no longer breaks every other model. A listing that cannot be parsed is reported as an
  undecipherable response rather than a network failure, and the connection-test notice includes the
  underlying message with the credential redacted (#990).

- **The auth store merges concurrent writes instead of dropping a key.** `auth.json` now takes the
  owner-only `auth.lock` claim for its whole read-modify-write and re-reads the document under it, so
  an `auth login`, the TUI's auth picker and the setup wizard's commit in another process no longer
  replace a key another process saved from an earlier read. The wizard's commit takes the auth claim
  beside the settings and provider-store claims before it seeds, a save that changed no key writes
  nothing, and a save that cannot take the claim refuses naming the file and the lock (#991).

- **The Windows PowerShell gate packs the decision model its template binds.** `scripts/verify.ps1`'s
  contract roundtrip still packed the four SDK packages from before `Lunate.Decisions.Model` became
  one, so the template's restore asked the feed the step had just packed — the only source a
  `Lunate.*` package may come from — for a package it did not hold, and `verify-powershell (windows)`
  failed with `NU1101` on every run since while the bash gate stayed green. The twin now packs and
  metadata-checks the same five packages as `scripts/verify.sh`, and the roundtrip's wiring test pins
  the two lists against each other and against the packages the template binds (#1000).

## [0.5.0] - 2026-11-21

### Added

- **Themes.** Every colour is now a semantic token — `accent`, `muted`, `error`, `success`,
  `warning`, `code`, `diff.add`, `diff.remove`, `prompt`, `notice` — behind three built-in themes
  (`default`, `ansi16` and `mono`) and a `theme.json` in the Lunate home that maps a token to an ANSI
  name, a 256-colour index or a hex value. `--theme <name|path>` selects the built-in or reads a
  token file for the run, `tui.theme` remains the persisted choice, the renderer downgrades a hex
  value by capability, and `NO_COLOR` still wins over every theme (#850).

- **`bash` can run in a Docker or Podman container.** `--env docker:<image>` or
  `--env podman:<image>`, or the user-scope `environment` setting, selects one long-lived container
  per session for every process-backed tool command; the workspace is bind-mounted at its host
  absolute path so the direct file tools, verified edits and the post-call change scan keep working
  untouched, while the state root, install prefix, `auth.json` and the engine socket are never
  mounted. The container is started with a keep-alive command so it outlives the gap between calls,
  cancel and timeout end the command's process group inside the container, the session
  marker is forwarded with `-e`, the header and `/context` name the environment and its readiness,
  and a Linux-only end-to-end test proves the path against a real engine (#627).

- **A container selection is refused where tool commands cannot run in it.** `lunate --acp` keeps
  tool commands on the host, so a user-scope `environment` value refuses the ACP start with exit
  code 2 and a message naming the setting and the modes that can run it, rather than serving an
  editor session whose commands would run host-side against the selection (#627).

- **Full screen for the interactive session.** `--fullscreen`, or `tui.fullscreen: true` in the
  settings file, moves the session onto the terminal's alternate screen after the first frame and
  restores the scrollback on every exit path — a normal quit, `Ctrl+C` and an unhandled exception.
  Inline rendering stays the default, and a terminal that cannot switch buffers keeps the session
  usable inline (#878).

- **Mermaid diagrams in answers.** A fenced code block labelled `mermaid` is drawn as a box diagram
  when it is a `flowchart`/`graph` (TD, TB or LR) or a `sequenceDiagram`; an unsupported diagram
  type, a parse failure and a drawing wider than the terminal each show the source with one line
  saying why, and a terminal without Unicode gets the `+ - |` and `< > ^ v` stand-ins with the same
  layout. A new Mermaid diagrams page documents the grammar in scope and the three fallbacks (#879).

- **The step limit is configurable, so print mode can run past 50 model calls.** `--max-steps <n>`
  sets a run's model-call ceiling for that invocation, and `maxSteps` in `settings.json` sets it for
  every run; both work interactively and in print mode, and a value that is not a positive integer is
  a usage error (exit 2). The default stays 50, and a run that reaches its configured ceiling still
  ends with `step_limit_reached` and `step_limit` (#875, #883).

- **The Mermaid renderer is its own Lunate-free library.** `Mermaid.Terminal` packages a C# port of
  mermaid-ascii's flowchart and sequence layout and drawing — Unicode and ASCII glyph sets, the
  frame/label runs a host paints separately, and the source-plus-reason fallback for unsupported
  input — with its own README, MIT licence credit and release package. `Lunate.Tui` consumes it as a
  project reference and keeps only the fence adapter, so diagrams are laid out by the port: box
  borders line up, arrows attach to their edges and the TUI and Provider APIs boxes no longer
  overlap. The Unicode drawing uses mermaid-ascii's `┌ ┐ └ ┘ ─ │` frame, `┄`/`┆` dotted strokes and
  `► ▼ ◄ ▲` heads, while ASCII keeps `+ - |` and `< > ^ v`; the documented parse, unsupported-type
  and width fallbacks and the 40-column floor are unchanged (#884).

- **Print mode accepts `--session-id <id>`.** A run can be named before it starts: the flag creates
  `<id>.jsonl` in the working directory's session directory when it does not exist and continues it
  when it does, so a supervisor can find the process by `--session-id <id>` on its command line and
  resume the same name later. The chosen id is the run's `sessionId` on `run_started` and
  `run_finished`; an id outside the session id grammar (1–128 characters from `A-Z`, `a-z`, `0-9`,
  `.`, `_` and `-`, starting with a letter or digit and without `..`) and a combination with
  `--session`, `--continue`, `--resume` or `--no-session` are usage errors (exit 2) (#870, #908).

- **A design proposal and an ADR draft for hook-based extensibility on observables.** The design
  records what Lunate already has — the typed intercepting hook catalogue and the closed
  `AgentEvent` stream that `--json` and ACP render — and compares it with Pi's `pi.on()` events and
  Claude Code's hooks on declaration, ordering, failure, interception and out-of-process reach. It
  decides one hot, session-scoped BCL `IObservable<AgentEvent>` per extension, delivered off the
  run's hot path through a bounded per-subscriber queue, error-isolated per subscription and unable
  to veto or modify a run; System.Reactive stays out of the contract (ADR-0007 confines it to the
  TUI live area); out-of-process parity keeps the hook catalogue it already has and gains the event
  stream as a declared projection on a later protocol version; `--json` and ACP remain projections
  of the same records. `adr/0040-hook-based-extensibility-on-observables.md` is proposed and awaits
  maintainer sign-off; the implementation lands in a follow-up card, so this pull request changes no
  behaviour (#897, #912).

- **Light and dark built-in themes.** `--theme light` paints dark ANSI inks for a light-background
  terminal, where the shipped pastel palette washes out, and `--theme dark` names the shipped
  palette itself; both join `tui.theme`'s accepted values in the same `--theme` > setting > default
  order, a `theme.json` still overlays whichever is selected, and neither changes the colour depth
  `NO_COLOR` and the detection rules decide (#918).

- **The release pull request's changelog edit is one command.** `scripts/changelog-assemble --release <version> [--date YYYY-MM-DD]` assembles the fragments, promotes `## [Unreleased]` to `## [<version>] - <date>` without the generated markers, leaves a fresh empty unreleased section, deletes the consumed fragments and bumps `<Version>`; it refuses, writing nothing, a version that is not newer, an existing release heading, an invalid fragment or a `--date` not spelled `YYYY-MM-DD` (#958).

- **The post-tag channel manifests are one command.** `scripts/fill-release-hashes v<version> --sums <SHA256SUMS>` rewrites the Homebrew URLs and `sha256` values, the Scoop version, URL and hash, and the winget `PackageVersion`, `InstallerUrl` and uppercase `InstallerSha256` from the release's checksum file; it refuses, writing nothing and naming the missing archive or the manifest whose shape moved, and a second run changes nothing (#963).

### Changed

- **The Mermaid diagrams page shows a worked `sequenceDiagram` example**, with the participant boxes,
  lifelines, message labels and note the terminal draws, and says how a label wider than the room
  between two lifelines is truncated (#881).

- **`Mermaid.Terminal` cuts an over-long sequence message label with an ellipsis** instead of
  widening the drawing, so a long message still fits the terminal it was drawn for (#881).

- **The keymap and full-screen pages name their example files under `docs/examples/`.** The keymap
  page now documents `keymap.json`'s shape, path precedence, overlay-by-id, disable and failure
  rules instead of only the `/settings tui.keys` remap; the full-screen page points at the same
  settings block as a file (#881).

- **The ported Mermaid flowchart renderer is pinned to mermaid-ascii's own golden output.** The TD
  and LR layout and drawing now carry upstream source-and-output pairs for a TD open-link chain, an
  LR back-link and an LR dotted link, compared character by character in both Unicode and ASCII,
  and glyph-rule tests assert that every Unicode frame glyph is one column wide, that the ASCII frame
  is ASCII only and that the two glyph sets draw the same geometry (#886, #893).

- **The C# 15 / .NET 11 feature inventory and target-framework recommendation are documented.** The
  four wanted features are union types, closed hierarchies, collection-expression arguments and
  labeled `break`/`continue`; union and closed types need `net11.0`, while the other two need only the
  SDK 11 compiler. The note also records the CSharpier/analyzer requirements and recommends moving
  the self-contained app to `net11.0` while multi-targeting the extension-facing packages
  `net10.0;net11.0` (#899).

- **The Mermaid examples are captured from the real renderer.** Four VHS tapes — a flowchart TD, a
  flowchart LR, a sequence diagram and an unsupported-type fallback — drive `Mermaid.Terminal`
  through a small example renderer, and a Linux workflow uploads the PNGs as the
  `mermaid-examples` artifact linked from the pull request as evidence, without joining `ci-ok`.
  `docs/mermaid.md` and the `Mermaid.Terminal` README embed the Unicode stills; the ASCII glyph
  drawing stays a text block (#887, #900).

- **CSharpier is pinned at 1.4.0 and the tree is formatted with it.** The new pin parses and
  formats the C# 15 constructs the next refactor slices need (union types, closed hierarchies,
  labeled `break`/`continue`, collection-expression arguments), where 1.3.0 reported a syntax
  error; `scripts/gate-tests.sh` formats one sample of each and fails by exit code when the
  pinned formatter cannot (#901).

- **Lunate runs on .NET 11.** The tool, the app, the self-contained release binaries, the TUI,
  `Mermaid.Terminal`, every internal and test project, the extension template and every published
  package — `Lunate.Contracts`, `Lunate.Extensibility.Abstractions`, `Lunate.Agent`, the harness's
  `Lunate.Ai` assemblies and `Lunate.Extensibility.Testing` — target `net11.0` with C# 15, and nothing
  multi-targets (#192, #902).

- **BREAKING** for `dotnet tool` users: the framework-dependent `lunate` package now carries a
  `tools/net11.0` asset and requires the .NET 11 runtime. The self-contained installers are
  unchanged and still need no runtime. **BREAKING** for an extension built elsewhere: there is no
  `net10.0` contract asset to bind to any more, so an extension for this host is `net11.0`
  (#192, #902).

- The extension template's extension project moves to `net11.0` with its test project, and the
  fixture solutions the gate restores move with the repository so they resolve against the pinned
  SDK's own targeting packs. The fixture that models a multi-target project writes that shape into
  its temporary copy at run time, so no project file in the repository declares two frameworks and
  the target-framework test reads the fixtures like any other project (#902).

- **The theme token file's `NO_COLOR` precedence and every colour form's colourless plan are
  pinned.** A running session whose `theme.json` colours all ten tokens under `NO_COLOR` emits no
  colour escape, and the named and 256-index colour forms resolve to no colour at a colourless
  depth beside the hex form already covered (#424).

- **The archived `tui-customization` change records the proof beside every task.** Each tick now
  names the pull request and the test class that carry it — the keymap (#671), themes (#856, #911),
  full screen (#878), Mermaid (#879, #881, #884, #900) and the docs and archive tail (#881) — so the
  change's record can be checked against the code without re-deriving it. The documentation pages,
  their example files and the archive itself landed with #881; this pull request adds only the
  provenance (#913).

- **The tool-output excerpt builds its line lists with collection-expression arguments.** The whole,
  tail and elided lists are one expression each — `[with(capacity: …), …]` — instead of a
  `new List<OutputExcerptLine>(capacity)` plus an `Add` loop, which deletes the three loops and keeps
  the capacity hint. The TUI project opts in to C# 15 for the construct on the pinned SDK 11, ahead
  of the `net11.0` target move (#905, #914).

- **A red push run on `main` files its own bug card, the way the nightly does.** The reporter job
  (`red-main-issue`, formerly `nightly-issue`) now runs on a push as well as on the nightly, reads the
  run's jobs and files one `kind/bug` card per failing job naming the leg and the run, or comments on
  the open card for that job — so a failure like #888's macOS theme-file timeout on a push is a card,
  not a failure someone has to notice. The card takes the lowest open version milestone (`0.5.0`
  rather than `backlog`, read from the GitHub API, so a release that closes its milestone retargets the
  next card), and an `area/tui` or `area/core` label only when the failing test's project decides it:
  the theme-file and repaint tests inside `Lunate.Coding.Tests` name `Lunate.Tui` and are `area/tui`, and
  a red job without a failing test in those projects carries no area label (#889).

- **The edit matcher and the skill scanner name the loop they leave.** A nested mismatch in
  `EditMatcher.FindMatches` is a labeled `continue` on the window loop instead of a `matched` flag
  and an inner `break`, and `SkillScanner.ScanState.Roots` leaves the root and directory walk with
  a labeled `break` instead of repeating `if (truncated) break;`; the cap still warns once and the
  set of matched windows, skills and warnings is unchanged. Labeled `break`/`continue` is C# 15
  syntax, so `Lunate.Coding` opts in to language version 15 on the pinned SDK 11, ahead of the
  `net11.0` target move (#906, #916).

- **The live area's input is a C# 15 union.** `LiveArea.LiveAreaInput` is a `private union` over
  the same input records instead of a private abstract record with a hand-written sealed subclass
  per case, and the reducer is one exhaustive match, so a new case without a rule fails the build
  rather than falling through to an unchanged state. The painted frame, the public contract and the
  tests are unchanged (#903, #920).

- **The auth verification fixtures wait for the task they later await.** The session posts the
  result notice from inside `VerifyAsync` and assigns `VerifyTask` when that call returns, so a loaded
  runner could paint the notice in that window and the fixture then read a null task. The three
  fixtures now wait for the field instead of only for the frame (#903, #920).

- **The contract's closed sets are C# 15 unions.** `AgentEvent` and `ExtensionEvent`, and the seven
  hook-result families (`ProjectTrustResult`, `InputReceivedResult`, `RunStartingResult`,
  `MessageCompletedResult`, `ToolCallingResult`, `TurnEndedResult`, `CompactingResult`), are `union`
  types over their case records, so the set of event kinds and hook outcomes is fixed at compile time
  and a consumer's `switch` is checked for exhaustiveness ([ADR-0043](adr/0043-contract-unions.md),
  superseding [ADR-0042](adr/0042-contract-closed-sets.md)). **Version note for extension
  authors:** every type name, case name, constructor and the `IHookResult`/`IHookPayload` markers are
  unchanged, so `new ToolCallingResult.Block("held")` and `is ToolCallingResult.Block` compile as
  before, and the hook wire and the `--json` event stream are byte-identical. What changes is the
  shape: an event is a struct that carries its case in `Value` (compare by value, read `Kind` where
  you read `GetType()`, and `events.OfType<T>()` keeps working through the contract's overload), and a
  type outside the contract can no longer add a kind or an outcome — adding one is a breaking contract
  change that moves the API version and gets its own note in
  [`docs/extensions/README.md`](docs/extensions/README.md) (#919, #921).

- **The transcript entries are a closed hierarchy.** `TranscriptEntry` is `closed` (C# 15), so its
  four entries are the whole set and the frame renderer's switch and the picker's filter no longer
  need a fallback arm; the compiler now rejects a new entry until both switches handle it. The
  rendering, the pick filter and the public API are unchanged (#904, #926).

- **The solution is laid out in feature folders.** Every project under `src/` groups its files by the
  feature they serve — `Lunate.Agent` into `Loop/`, `Sessions/`, `Decisions/` and `Tools/`;
  `Lunate.Coding` into 24 feature folders; `Lunate.Protocols` into `Acp/`, `Mcp/Client/` and
  `Mcp/Server/`; the AI, Contract, Extensibility, Tui, Roslyn and Mermaid projects the same way — and
  the test projects mirror those folders. The rule is one sentence: a folder groups files by feature
  and never changes a file's namespace, because a namespace records compatibility, not location
  (`src/Lunate.Contracts` still declares `Lunate.Agent` and `Lunate.Ai` types for its type
  forwarders). `tests/Lunate.Coding.Tests/LayoutRuleTests.cs` enforces it in both directions — every
  `src/` feature folder has a mirrored test folder and no test folder exists without one — and
  `CONTRIBUTING.md` and `docs/dev/architecture.md` state it (#695, #927).

- The two folders that had become namespaces fold back into their assembly's namespace:
  `Lunate.Protocols.Acp` → `Lunate.Protocols` (its types are unshipped) and `Lunate.Tui.Platform` →
  `Lunate.Tui` (internal types). No shipped public member changes (#695, #927).

- The decision layer loses a duplicated request validator: `Lunate.Agent` already validates every
  request before it sends one, so `Lunate.Ai.Decisions` no longer re-checks the same object, and the
  question kind is named `YesNo` (#695, #927).

- **The decision model has one home.** The second request/result set in
  `Lunate.Contracts/Decisions/` is gone; `Lunate.Ai.Decisions` owns the one model — request, question,
  kinds, answer, box and result — and the engine, the chat adapter, the System One transport, the
  `decide` tool, the ask-user suggestions, the wizard check and the extension-facing
  `IDecisionService` all use it, with no mapping between two shapes. The contract keeps only the
  `DecisionProbability` record its `DecisionEvaluated` event publishes, and the edge runs
  `Lunate.Ai.Decisions` → `Lunate.Contracts` (ADR-0044). The decision types were never shipped, so no
  published consumer changes (#695, #927).

- **A red verify leg names the step it failed in, where a reader of the run can see it.** A red `ci.yml`
  leg on `main` is triaged from the check run — the job page of a public run answers "Sign in to view
  logs" — and the gate printed its steps but never named the failing one, so the card for
  `verify (windows-latest, 1/4)` of run 44051817008 could carry nothing finer than "Process completed
  with exit code 1". The gate's exit trap now reports the step it stopped in, with its exit status and
  duration, as an `::error::` annotation and in the job summary; the annotation is the one piece of a
  red leg the annotations API returns without an account. The report is pinned through bash for the
  four cases it has — a failed step, a green exit, a failure before the first step and the summary —
  and the platform profile runs that test (#942).

- **The red-main triage starts at the head of `main`, because a card can arrive stale.** Run
  `44052312654` reddened `verify-powershell (windows)`, `verify (windows-latest, 2/4)` and
  `verify (macos-latest, 2/2)` — the three legs whose extension-template roundtrip restores the feed
  the step has just packed — and the reporter filed a card for each. `#939` fixed all three while that
  run was still finishing, so the next push run, on `b062f74d`, was green in every leg and none of the
  three cards had a tree left to change. The contributor guide now says so: a card whose leg is green
  on the most recent push run of the same job, with a sibling card from the same run closed by the
  merge that fixed it, is a duplicate to close rather than a change to make (#944).

- **`AGENTS.md` names the contract's two ADRs.** The architecture rules now point at
  [ADR-0043](adr/0043-contract-unions.md) for the C# 15 unions behind `AgentEvent`,
  `ExtensionEvent` and the hook-result families, and at the
  [ADR-0042](adr/0042-contract-closed-sets.md) it supersedes, so the decision is one link away
  from the rules a contributor reads (#967).

### Fixed

- **The bash guard names a nested macOS sandbox instead of claiming the command runs unconfined.**
  Inside an existing `sandbox-exec` session macOS refuses a second profile, so the guard cannot add
  its own rules; it now says so once, names that its state-root, install-prefix and `auth.json`
  rules are not applied, and keeps the outer sandbox as the effective boundary (#874).

- **`usage_updated` carries `costUsd` for a model whose provider echoes a bare wire id.** The price
  lookup now resolves the record's model in the scope of the provider the run selected, so
  `opencode-go/deepseek-v4.1-flash` reports its cost instead of staying unpriced because another
  preset serves the same wire id. The cost limit prices through the same lookup, so a `--max-cost`
  that the launch accepts is counted against the spend the stream reports (#876).

- **The tool child keeps git's environment configuration whole.** `GIT_CONFIG_COUNT`,
  `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` now reach a tool child together, so a session whose
  git is configured through the environment — the lane's `credential.helper` empty, `gc.auto=0` and
  `maintenance.auto=false` among it — runs `git status`, `git commit` and the post-bash change scan
  instead of failing with `error: missing config key GIT_CONFIG_KEY_0`. `GIT_CONFIG_KEY_<n>` was the
  one member the credential-shape rule withheld; `*_API_KEY`, `*_TOKEN` and the other credential
  names are still withheld (#871, #877).

- **Print mode accepts `--` as the end of options.** `lunate -p -- "<prompt>"` — with or without
  `--json` — now passes everything after the marker as the prompt, so a prompt that begins with `-`
  is never read as a flag, and a `--acp` or `--no-extensions` inside the prompt no longer changes
  the mode. `--` with no prompt is still the missing-prompt usage error (exit 2) (#869, #885).

- **A theme file with an unknown token is reported token first.** The warning read
  `theme: <path> names the unknown token '…'`, and the live area caps a notice at four lines: with
  macOS's long `/var/folders/…/T` temp root the path spent them at 80 columns, the token never
  reached the terminal, and `InteractiveSessionThemeFileTests.An_unknown_token_warns_and_the_built_in_theme_stands`
  timed out on the macOS push run. It now reads `theme: unknown token '…'; the valid tokens are …;
  the file is <path>`, so a long path can only lose its own tail, and the test reads the theme file
  from a short and from a deliberately long directory (#888, #890).

- **The gate's offline fixture restores find the SDK's targeting packs again, so the .NET SDK 11 pin
  holds.** An SDK bundles targeting packs only for its own framework, so under SDK 11 a `net10.0`
  fixture asks for `Microsoft.NETCore.App.Ref` 10.0.15 — plus the ASP.NET Core ref and apphost packs —
  and the restore's cleared source list had nowhere to fetch them from, which failed 21 tests on macOS
  and Windows (#892). The fixtures' `NuGet.config` now names the machine's NuGet global packages folder
  — where the repository's own build restores exactly those packs — as a read-only fallback folder: no
  feed is named, the per-fixture package folder and isolation stay, and a failure names the fallback
  folder it used (#895).

- **The first-run Escape test runs on macOS again.**
  `InteractiveSessionFirstRunTests.Escape_dismisses_the_first_run_offer_without_a_write` was skipped
  at runtime on macOS while the flake in #817 was open; the fix — waiting for the dismissed offer
  before typing — is in, the quarantine has nothing left to hold off, and the skip is gone
  (#837, #909).

- **A CI leg GitHub never gave a runner is retried instead of filed as a code failure.** The push run
  `43904858046` went red on `main` with nothing failing: `verify (macos-latest, 1/2)` and
  `perf (macos-latest)` were cancelled before their first step — GitHub's own annotation was "The job
  was not acquired by Runner of type hosted even after multiple attempts", beside its macOS arm64
  capacity notice — while every job that did get a runner was green. A job that never started is not a
  red job: it now files no card and gets no comment, and the run's own summary names it — also when
  another job that ran is filed as its own card, so no run loses sight of a leg it did not file. Such a
  run is a
  runner-capacity red, and `.github/workflows/ci-capacity-retry.yml` reruns that run's failed jobs once
  when it completes; the attempt the retry budget does not cover says in the summary that the rerun is
  the remedy. The derived `ci-ok` aggregate and the reporter are never named as abandoned legs, and a job
  that ran is never retried this way, so no executed failure is retried away (#923).

- **A CI job that never got a runner no longer files a bug card.** GitHub concludes a job it never
  acquired a hosted runner for as `cancelled` with `runner_id: 0` and an empty step list — "not acquired
  by Runner of type hosted even after multiple attempts" — and the red-run reporter filed a `kind/bug`
  card for such a leg that no change in this repository could close: one macOS capacity shortage filed
  two cards for a single push run, one of them for the perf leg that a push does not gate on. The
  reporter now files only for a job that ran and did not pass; a `cancelled` job that reached a step, a
  job that held a runner, and a job whose step list or runner id is missing still file, so the rule fails
  closed. The run's own log names each unstarted job together with the run link and says that a rerun is
  the remedy, including on a run where another red job still files a card (#922).

- **A docs path a test names without reading it no longer reddens the docs profile.**
  `scripts/no-docs-references.sh` accepts the docs reference a test only excludes from its scan when
  it is registered per file and spelled exactly, and prints the allowance on every run, so
  `TargetFrameworkTests`' exclusion of the spike records under `docs/dev/spikes` is no longer reported
  as a repository read; any other docs path in that file, and a read call on the allowed line, still
  fail. The guard is also a step of the platform checks and of the shared tree checks now, so a test
  that does read `docs/` is red on the pull request that adds it and on the push to `main` instead of
  only on a prose pull request (#929).

- **The extension template's tool-calling switch keeps the fall-through arm its own README asks for.**
  `Describe` matched `ToolCallingResult.Proceed` and `ToolCallingResult.Block` with no `_` arm: that
  is exhaustive only against the union the host compiles today, while a copy of the template pins the
  published contract, whose family is not a closed set, so the same source does not compile there. The
  macOS `verify` leg built the template against the published `1.16.0` package instead of the freshly
  packed one and reported `CS8509` at `TemplateToolCallingHandler.cs:31`, an error under
  `TreatWarningsAsErrors`. The switch now names the cases it knows and logs `unrecognised` for any
  other, so the template builds against both contract shapes (#933).

- **The verify gate and the copy end-to-end test prove this checkout's contract, not a published
  one.** The contract roundtrip and `ExtensionTemplateCopyEndToEndTests` pack the four SDK packages at
  the version the release carries and build the packaged-extension template against that feed, but a
  machine's global packages folder already holds a copy of the same id and version from the release,
  and NuGet binds an installed copy before it asks any source. So `verify (macos-latest, 1/2)` built
  the template against the published 1.16.0 contract and failed on the switch the hook-result unions
  close (CS8509), while `verify (macos-latest, 2/2)` ran the copy test, where that same contract
  compiled with only a warning outside `Directory.Build.props` and failed at load with a
  `TypeLoadException` on `HandleAsync`. Both restores now use a packages folder of their own, name the
  feed they just packed as a source, and build from the assets file that restore wrote — in
  `scripts/verify.sh`, its `verify.ps1` twin and the copy test; tests pin the wiring and the restore
  behaviour the isolation exists for (#932).

- **The verify gate's PowerShell twin and the copy end-to-end test prove the contract from the feed
  they just packed.** `verify-powershell (windows)` of run 44033633019 went red with
  `verify (windows-latest, 1/4)`/`(2/4)`: a release also serves `Lunate.Contracts` on nuget.org under
  the same id and version, so which source answers is a source order, an HTTP cache and a machine's NuGet
  configuration rather than the gate's intent. #937 gave `scripts/verify.sh` a `nuget.config` of its own
  with a `packageSourceMapping` that lets a `Lunate.*` package come from the packed feed and from
  nowhere else; `scripts/verify.ps1` and `ExtensionTemplateCopyEndToEndTests` — the two remaining places
  that restore the template against the freshly packed feed — now carry the same configuration, restore
  through `--configfile`, and no longer name a source at all (#936).

- **The configurations the gate writes escape the path they name.** The feed path is written into an
  XML attribute, and a temp directory may hold `&` (Windows allows it in a profile path) or `<` (valid
  on Unix): written raw, `nuget.config` is malformed XML and the restore fails before it can prove
  anything, which would redden the same Windows legs for a reason that has nothing to do with the
  contract. `scripts/verify.sh` (`xml_attribute`), its `verify.ps1` twin (`ConvertTo-XmlAttribute`)
  and `ExtensionTemplateCopyEndToEndTests` (`XmlAttribute`) now encode the five characters an
  attribute cannot carry raw, for the contract roundtrip's configuration and for the extension
  package roundtrip's; a test runs the bash helper and parses the result back as XML, and pins that no
  configuration site interpolates a raw path (#936).

- **The extension-template copy end-to-end test gives every child `dotnet` folders of its own.**
  `verify (windows-latest, 2/4)` is the shard that runs the copy test (#938). Its four `dotnet pack`
  children restore and build this repository, so without a packages folder of their own they fill
  the runner's machine-wide one and read whatever an earlier job left there; without an
  `--artifacts-path` of their own they also write `obj/project.assets.json` beside every packed
  project, naming a temp packages folder the test deletes, and the worktree's next build fails on
  it. Every child the test starts now pins `DOTNET_CLI_HOME`, `NUGET_PACKAGES`,
  `NUGET_HTTP_CACHE_PATH` and `TMPDIR`/`TMP`/`TEMP` to the test's own folders, disables the MSBuild
  server and node reuse, uses one node, and the packs build under an `--artifacts-path` inside the
  test's temp directory. The gate's `FixtureRestore` already pins the same set for its own child
  restores; a wiring test pins the copy test's set and its artifacts path (#938).

- **The verify gate's contract roundtrip binds the feed it just packed, not a released copy.**
  `verify (windows-latest, 1/4)` went red on the push of `49e4b54e` together with the other two legs
  whose gate restores the template against the packages the step had just packed, while every other
  leg passed: with the packed feed merely listed first among two sources, which source provides
  `Lunate.Contracts` 1.16.0 — the folder feed or nuget.org, which serves the same id and version from
  the release — is left to source order, the HTTP cache and the machine's NuGet configuration. The
  roundtrip now writes a `nuget.config` of its own with `packageSourceMapping`, so a `Lunate.*`
  package can only come from the packed feed and nuget.org only serves the test SDK; `--configfile`
  keeps the runner's own configuration out of the run. The wiring test pins the mapping and a
  stand-in package pair on two local folder feeds pins the restore behaviour it exists for (#937).

- **A red run's card names the step that failed and the tests the log names.** The card filed for
  `verify (macos-latest, 2/2)` of run 44052312654 said only which leg went red, so the session that took
  it had to read the run's jobs through the API before it could start — and the leg's shard runs nothing
  that commit `7e9d0088` had changed, so the answer was in the run, not in the diff. Both facts are in
  documents the reporter already holds: `scripts/ci-issue-triage` now reads the job's first step that did
  not succeed from the run's jobs document (`--failed-step-json --job-id`) and the failing test names from
  the log the reporter downloads for the area label (`--failed-tests-file`), and the card body carries
  them — the first five names, with the count when the log names more. A job whose document holds no
  failed step and whose log names no failing test (a build, format or perf leg) writes neither line: the
  card states what was read, never a guess (#945).

- **A red test step names the tests it failed on, in the run's check run.** `verify (macos-latest, 2/2)` of
  run 44189133429 failed its test step twice, and the annotation #942 added put the step in the check
  run — `verify: the test step failed (exit 1, 875s)` — but not the test: the failing line existed only in
  the job's log, which answers "Must have admin rights" to anyone without a session, so the card named no
  test and the red could be located but not attributed. The gate already reads those lines for the flake
  ledger, so the same pass output now names up to five of them as `::error::` annotations and in the job
  summary, from the three line shapes `record_flake` and `verify-test-runner.ps1` read. A pass that
  passed on its retry, an output with no failing-test line and a missing output report nothing (#948).

- **A red startup budget names the measurement it failed on, in the run's check run.** `perf (macos-latest)`
  of run 44466042157 failed its `Startup budget (dedicated measurement)` step with the annotation "Process
  completed with exit code 1" and nothing else: `scripts/perf.sh` printed the floor, median and budget into
  the job's log, which answers "Must have admin rights" to anyone without a session, so the card could not
  tell the shared macOS runner's known 300-330 ms noise from a doubled startup. The gate now prints the
  sentence it fails on as an `::error::` annotation and into the job summary — the floor, the median, the
  budget and, when the noise policy retried, the first attempt's floor — and names an unreadable hyperfine
  JSON the same way. A leg that measures without enforcing (`STARTUP_BUDGET_ENFORCE=0`) annotates nothing
  on any failure — a breach and an unreadable measurement alike — because it is green and the annotation
  would accuse it (#950).

- **A red test pass names what it failed on, from both attempts.** `verify (macos-latest, 2/2)` of run
  44466042157 failed its de-AT pass twice and the check run carried only `the test (de-AT culture) step
  failed (exit 1, 782s)`: the report read the final attempt's output alone, so a first attempt that failed
  on a test and a retry whose session aborted left nothing to name — and a pass that prints no
  failing-test line at all, which is what an aborted session, a crashed host or a module that never
  started looks like, had nothing else to offer either. The gate already holds both outputs, so the first
  attempt's failing tests are named with the retry's — each test once, five at most — and a pass without
  any test name reports up to three of its failed modules, with the passed, failed and aborted counters
  the module line carries, and the run's own verdict line without the exit-code link it ends with, in the
  same `::error::` annotations and job summary (#951).

- **A red leg names the test it failed on even when the runner colored its output.** `verify
  (macos-latest, 2/2)` of run 44722124911 failed its de-AT pass twice with the runner's verdict "at least
  one test failed", and the check run carried only that verdict: GitHub Actions sets `GITHUB_ACTIONS=true`,
  which makes Microsoft.Testing.Platform color its output even into the redirected file the gate reads, so
  every failing line arrived as `\x1b[31mfailed\x1b[m <test>` and `... \x1b[31mfailed with 1 error(s)\x1b[m`.
  The gate's readers now strip the escape sequences before matching, so the check run's annotations, the
  flake ledger and the card the nightly files name the same test from a colored log as from a plain one —
  and the card carries the area label the colored failing test decides (#954).

- **A first run's `/setup` no longer races the first-run `/auth` offer.** A first run offers the `/auth`
  picker once, after composition, and that offer is titled "Select provider" like the setup walk's first
  step. `SetupWizardEntryMenuTests.A_first_run_keeps_the_full_walk` typed `/setup` as soon as composition
  finished, so the offer and the command raced: a key read while the offer is up belongs to the picker,
  `/setup` is inert in it, and its Enter confirms the first preset and starts a credential prompt — the
  walk never opened and the test's "Select provider" wait expired after 60 seconds. That is the failure
  `verify (macos-latest, 2/2)`'s de-AT pass named in run 44739221460, the same leg that was red three
  times before with no failing test named; under load it reproduced here in both cultures (4 of 20 de-AT
  and 3 of 14 en-US runs) with the session diagnosis showing the credential prompt
  `API key for openai:` (trailing space included) as its last write.
  The test now dismisses the offer and waits for its frame to leave before typing `/setup`, so its wait
  can only be satisfied by the walk's own picker: 0 of 22 de-AT and 0 of 16 en-US runs after the change
  (#956, #957).

- **The release gate proves the tag's own changelog heading.** `scripts/changelog-assemble --check --tag <tag>` fails, naming what it expected and what it found, unless the first heading below `## [Unreleased]` in `CHANGELOG.md` is `## [<version>] - <YYYY-MM-DD>` and `Directory.Build.props` carries the tag's `<Version>`, so a release cannot publish notes under another version's heading (#959).

- **The changelog's own shape is checked before it is assembled.** `scripts/changelog-assemble --check`
  and `--write` now refuse a `CHANGELOG.md` whose unreleased section or version sections the assembler
  cannot read reliably, with one diagnostic per finding naming the file, the line and what was found
  there: a `##` or `###` heading repeated within one version section, a non-blank line outside any
  `###` heading in the unreleased section, and a second `## [Unreleased]`. Before, a second
  `### Added` silently dropped the earlier block's hand-written bullets while reporting the tree as up
  to date, a stray bullet was carried outside every heading into the next release, and everything
  under a second unreleased heading was never assembled or released. The write also counts the entries
  the generated marker region does not own before and after, and refuses, writing nothing, when the
  counts differ, so a write can never carry fewer entries than it read (#960).

- **A changelog fragment's links are rewritten for the repository root.** A fragment is written from
  `changes/`, so its link to an ADR reads `../adr/0043-contract-unions.md`; assembled into
  `CHANGELOG.md` at the root it pointed one level above the repository and failed the documentation
  link check — three 0.5.0 jobs did, and the release was edited by hand to get through. The assembler
  now resolves every relative link destination against the fragment's own directory and emits it
  relative to the root (`adr/0043-contract-unions.md`, `changes/README.md`), leaving an anchor, a root
  path, a URL and a link inside inline code as written, and it refuses a fragment whose link leaves
  the repository from `changes/`, naming the fragment, the link and the path it resolves to, so the
  author fixes it in their own pull request instead of during a release. `scripts/changelog-assemble
  --self-test` proves the rewrite and the refusal, and `changes/README.md` states the rule (#968).

## [0.4.0] - 2026-11-14

### Added

- **The setup wizard walks back, forward and in modes.** Every step keeps its answers, `←`/`→` move
  between answered steps, a returning entry menu edits several settings in one pass, a multi-select
  binds several routing profiles, and a Quick walk asks the minimum while naming every default it
  skipped and the command that changes it (#681, #682).

- **One wizard run configures several providers.** A second provider is collected in the same walk,
  a duplicate name asks for a rename, a credential already stored is reused by reference, and every
  provider lands in one commit and one review (#683).

- **Fast and decision usages can come from any provider.** Each usage step offers the providers
  configured in this run, so a provider set up inline reaches the same review and the same commit,
  and `usages.chat` keeps its own profile (#684).

- **The wizard shows a file manifest and a write receipt.** Before the summary confirms, every
  staged value is grouped by the file it will reach, with the routing profiles the multi-select
  confirmed and never a typed key; after the commit, a receipt names what was written and what was
  left alone (#685).

- **A normal writer no longer loses the wizard's commit.** The commit takes the settings and
  provider-store claims before it seeds its bodies, and an unclaimable commit refuses without
  writing (#668).

- **A documentation checker and navigation manifest.** `scripts/docs-check` keeps every relative
  link, `#anchor`, redirect stub and `docs/docs.json` navigation entry honest, and its self-test plus
  Python suite pin the failure paths; it runs in the docs and platform verify profiles and the
  always-on tree checks (#749).

- **Per-PR changelog fragments.** Each pull request writes `changes/<number>.md` and never edits
  `CHANGELOG.md`; `scripts/changelog-assemble` folds the fragments into the unreleased section in
  pull-request order, the release pull request runs it, and `ci-ok` refuses a changelog edit from
  any other pull request (#794).

- **A fragment bullet may cite several pull requests.** The line ends with one or more references —
  `(#681, #682).`, the changelog's own existing shape — so a change that landed under several pull
  requests keeps its wording, and the assembler's `--check` is proven on a copy of this repository's
  own fragments (#794).

- **A release tag must come from a merged release pull request.** The Release workflow refuses a
  tag whose commit is not on `main` or not associated with a merged release pull request, and
  `scripts/release-contract` reads the published release back after the assets are attached; the
  lane's own release and merge execution stays tracked in lunate-lane#21 (#794).

- **The Automate and Reference documentation groups are complete.** `print.md`, `json-events.md`,
  `acp.md` and `ci.md` document one-shot, machine-readable, editor-driven and unattended use, and
  `cli.md`, `providers.md` and `environment-variables.md` carry the look-up tables; the pages they
  moved out of link them, and a `scripts/docs-check --run` pass compares every option in `cli.md`
  with `lunate --help` in both directions (#827).

- **The first published SWE-bench Verified run is pinned, reproducible and committed.** The run
  definition names five Verified instances (every 100th id in lexicographic order), one budget
  OpenCode Go model and one frontier OpenRouter model, a single US$5.00 cost cap and a 50-step
  parity limit; `scripts/eval/swebench_run.py` runs the Lunate and mini-swe-agent arms on that
  same definition, prices every row, and takes every resolved count from the official harness.
  The published run `rerun-624-bosgame-2` resolved 2/5 and 4/5 for Lunate against 5/5 and 5/5 for
  the mini-swe-agent baseline, spent US$1.6157 of the cap, and records every failure; the README
  benchmark sentence now cites that measured pilot, including that the baseline was ahead, instead
  of the saturated C# suite (#624, #839).

- **A run's evidence is committed where its summary links it.** `rerun-624-bosgame-2` ships each
  instance's submitted `predictions.jsonl` and the official `report.json` for every instance that
  produced a patch under `eval/swebench/runs/`, every instance row of the committed summary and of
  the write-up points at it instead of a machine-local path, and the orchestrator's default work
  tree is the tracked `eval/swebench/runs`, so a clean checkout can follow a published resolved
  count to its official verdict (#624, #839).

### Changed

- **A code-owner review gates the files that can change what runs.** `.github/CODEOWNERS` names
  `@wdaniel1993` as the owner of `adr/`, `.github/`, `AGENTS.md` and `.agents/`, so the
  `protect-default` ruleset can require review from a code owner on the decisions, the workflows
  and the machinery that decides what CI enforces, and the instructions and skills every agent in
  this repository follows; every other path stays on the model review (#804).

- **The documentation check is written down as a contract, not just wired into CI.** `repo-quality`
  now states that every relative link and `#anchor` on the user and maintainer pages resolves, that
  every redirect is the four-line stub, that `docs/docs.json` lists each user-path page exactly once
  and that every page carries a runnable marker or a `proseOnly` reason; `ci-pipeline` names
  `scripts/docs-check --check` in the OS-independent set, in the docs profile and in the
  documentation-only push, so deleting the step is a spec change instead of a quiet regression
  (#818).

- **The maintainer documents live under `docs/dev/`.** The documentation map, the implementation
  plan, the architecture diagrams, the release runbook and the media set move there, their relative
  links follow and `AGENTS.md` names the new paths; `docs/README.md` and `docs/guide.md` keep a
  moved-page stub for one release so older links still land, and the repository-quality and
  distribution specs name the moved pages so the source of truth matches the tree (#751).

- **A misdeclared reasoning style cannot change the wire parameter.** A harness test sends a model
  declared `budget` on an OpenAI-compatible family and one declared `effort` on the Anthropic
  Messages family, so a regression back to the declared style fails the suite instead of shipping
  (#601, #828).

- **Settings and key bindings have a reference page of their own.** `settings.md` and
  `keybindings.md` carry the generated tables, and the guide, the TUI comments and the remaining
  cross-links point there instead of at the pages those tables left (#776, #829).

- **The tool child withholds credential-shaped variables by default.** A `bash` child no longer
  inherits a variable whose name has a `KEY`, `TOKEN`, `SECRET`, `PASSWORD` or `CREDENTIAL` part
  (split on `_` and `-`, case-insensitive), so `GITHUB_TOKEN` and `AWS_SECRET_ACCESS_KEY` stay out of
  it while `MONKEY` and `OPENAI_BASE_URL` arrive; one exact name in `toolEnvironment.passthrough`
  admits a withheld variable back (#741).

- **The picker lifecycle has one owner.** Open, move, filter, confirm, navigate and dismiss are
  messages applied in order by one consumer, `PickerOwner`, which is the only writer of the picker
  state and the only poster of `SetPicker(...)`. A dismissal can no longer clear or replace a picker
  another thread is installing, the wizard's pick is completed by the same owner, and the two
  regression seams that paused a transition mid-flight are gone (#735).

- **The interactive session has a page per task.** `quickstart.md`, `models-and-providers.md`,
  `decisions.md`, `export-copy-debug.md` and `terminal-setup.md` each own one job the first-run and
  session pages used to carry together — the wizard walk, the provider, credential, profile and
  catalog choices, the optional decision layer, `/copy`, `/export` and `/debug`, and the terminal
  matrix with the shell the `bash` tool resolves. `usage.md` keeps only the session, opens with what
  it answers and links the neighbours from Related instead of repeating them, and `first-run.md`
  keeps a four-line moved stub for one release (#753, #842).

- **The CI gate is sized by the event.** A pull request builds and tests on `ubuntu-latest` only, the
  merge queue runs the Ubuntu test gate without repeating the pull request's changes decision,
  changelog guard, platform/docs checks or PowerShell twin, and the full Ubuntu/Windows/macOS matrix
  with the PowerShell twin and the perf measurement runs on a push to `main` and the nightly. CodeQL
  leaves pull requests for the push to `main` and its weekly schedule (#831).

- **A red nightly files its own bug card.** One `kind/bug` card per failing job in milestone `0.4.0`,
  naming the job and the run link, commented on while an open card for that job exists instead of
  filed again (#831).

- **The documentation has an entry point.** `docs/index.md` opens the user path with the governing
  thought — the docs are organised around what you want to do — and lists every task group with the
  page that owns each one; `scripts/docs-check` keeps that list equal to `docs/docs.json`.
  `docs/how-lunate-works.md` gives the mental model the guide held alone: the turn loop, the tools
  and approvals, the context and compaction, sessions and the three modes, each linking the page that
  owns the detail. `configuration.md` moves from Use it to Customize, the README's Get started and
  capability links lead into the index, and the moved-page stubs stay for one more release (#757, #844).

- **Every user-path page closes with Related, and its example is checked.** The extension authoring
  and reference pages now end with a **Related** section like the rest of the user path, and the
  pointer at the end of `docs/dev/README.md`'s writing guideline records the pyramid shape the
  0.4.0 information architecture asks for. Seven pages that quote a real config document or command
  gained the marker `scripts/docs-check` reads — the Roslyn MCP host config and the remote manifest
  are config examples, the package, trust, extension-test and troubleshooting commands are
  `run: no` with their reason — and the remaining `proseOnly` entries state why the page has
  nothing the checker can run instead of announcing a slice that already landed (#614, #845).

- **`AGENTS.md` and the `openspec-git-discipline` skill describe the lane the repository actually
  runs on.** One implementation pull request per card, the archive as its last commit landing before
  review, a rework redoing it, and the reviewer reading the proposal delta first; an unattended worker
  decides within the card, records its `grill-me` answers under **Intent decisions** in the pull
  request (a missing list is a send-back), and keeps propose-and-stop only for an ADR-level decision;
  a conflict under `openspec/specs/` is reverted and re-archived, never hand-edited. `CONTRIBUTING.md`
  stops describing the proposal waiting on `main` and the archive added after review, and the
  `repo-quality` spec records the same rules (#849).

- **The merge queue runs the tree checks, and `ci-ok` requires them.** A `merge_group` run now runs
  ADR numbering, the spec-archive rule, the generated docs regions, the docs link/navigation check and
  the docs lint against the batch's base commit, so a batch in which two pull requests each took the
  same free ADR number is rejected by the queue instead of reaching `main` (#854).

- **One command list for the tree checks.** `scripts/tree-checks.sh` holds the five commands, and both
  the merge-queue job and the push-to-`main` workflow call it, so the two triggers cannot drift
  (#854).

### Fixed

- **Reasoning parameters follow the resolved API family.** A model whose declared `reasoning`
  style disagrees with its resolved API family now sends the parameter that family accepts —
  Anthropic extended thinking for `anthropic-messages`, reasoning effort for the OpenAI-compatible
  and Google families — with the declared style kept as metadata and fallback (#601).

- **`--help` names the `cache prune` and `extensions reload` subcommands.** Both commands ran but
  neither appeared in the process synopsis; `lunate --help` now lists each with its one-line
  description, and a test pins the two lines against the help output (#780).

- **The first-run flake no longer depends on which task the thread pool runs first.**
  `InteractiveSessionFirstRunTests.Escape_dismisses_the_first_run_offer_without_a_write` waited for
  the picker's frame and then typed `/quit` in the window before the walk behind the offer had
  cleared the session's turn flag; the quit took the follow-up queue's path, which ends the run
  without clearing the input line, so the prompt still held the text. The fixture now waits for the
  dismissal to finish, and says in the test and its support file what it depends on (#817).

- **The project MCP composition tests record trust where a session reads it.** The four
  project-file scenarios now key their trust record by the repository identity — the git common
  directory when the temp workspace sits inside a repository, the worktree root otherwise — and
  name the file by the canonical path the composition reads, so the suite passes in a checkout as
  well as outside one. A dedicated scenario pins that identity seam without relying on where
  `TMPDIR` points (#824).

- **No current document names the pre-move `docs/spec/`, `docs/spikes/` or `docs/eval/` paths.** The
  `extensions` spec points at the extensibility contract and the Roslyn migration baseline in their
  `docs/dev/` homes, and `scripts/docs-check` no longer lists the old prefixes as records or
  maintainer pages, so a page reintroduced there is reported instead of silently exempt (#825).

- **The scripted-setup example runs as written.** The `lunate setup` example in `docs/ci.md` names
  a model that declares a reasoning style, carries a placeholder key and `--no-test`, and is marked
  `run: offline`, so `scripts/docs-check --run` executes it instead of a reader meeting exit 2
  (#826).

- **`ci-ok` judges the live head, not the run's payload.** A rerun of a draft or older run now reads
  the current head's newest required-job attempts through the API, a still-running ready gate fails
  with the jobs named, and draft and ready runs use separate concurrency groups, so a draft run can
  neither redden nor cancel the ready verdict (#830).

- **An incomplete gate is red.** `ci-ok` reads the verify matrix's shard count from the legs that ran
  and fails, naming it, when a leg the plan requires has no check run on the head, so a missing shard
  can no longer ride on the shards that passed (#830).

- **The tool-environment tests no longer race a session's settings resolution.** The
  `tool-process-environment` collection now runs alone instead of merely sequentially with its own
  tests, so a session composed by another test cannot clear the process-wide pass-through list
  between a test's configure and its spawn, and a guard test pins the collection definition (#846).

- **The specs name the documentation pages that exist.** The CI prose example points at
  `docs/dev/guide.md`, and the key-table requirement names `docs/keybindings.md` instead of the guide,
  so the source of truth no longer sends a maintainer to a redirect stub or to a page that does not
  own the table (#848).

- **The CI-gate decision record gets its own number.** Two records landed on `main` as ADR-0036, which
  fails `scripts/check-adr-numbers.py` and so reddens the `verify-docs` profile; the later one, the
  per-event CI gate, becomes `adr/0037-ci-gate-sized-by-event.md` while the earlier tool-child record
  keeps `0036` (#848).

- **The `ask_user` repaint test no longer depends on the question picker's 300 ms arm window.**
  `LiveSurfaceRepaintTests.The_question_tool_repaints_without_leftover_rows_at_40_columns` advanced
  the fake clock exactly 300 ms past the picker's frame and then typed its answer. When the arm
  landed inside that advance the answer fell on the window's closed edge and was dropped, so the run
  waited for a decision no key could deliver and the next chat call never started. The picker now has
  the approval panel's seam (the next key's arm and an expire that does not move the clock), and the
  harness's `WaitForQuestionAsync` returns only once the next key decides (#863).

- **The spawn descriptor-list test no longer reads another test's pipe ends.** Its
  `spawn-descriptor-table` collection now runs alone, so no process another collection starts can
  leave a descriptor of its own in the parent's table while the probe children start, and a
  reflection test pins the collection definition (#865).

- **The setup-wizard multi-select test answers the prompt it waited for.** The routing-profile
  description loop waited on the generic `What is profile '` prefix, which the previous prompt's
  frame still carries, so a loaded runner could accept the typed answer before the next prompt
  opened and queue it as a follow-up instead of answering the prompt; the menu row then never
  arrived. Each round now waits for its own profile's prompt, and the test passes under de-AT and
  en-US (#866).

- **Settings and provider-store writes survive a second process.** Both stores held only an
  in-process lock, so two Lunate processes that each read first could each replace the file and the
  later one silently dropped the earlier change. Each read-modify-write now takes an owner-only
  `settings.lock` / `providers.lock` claim beside the file, waits a bounded time and merges, or
  refuses without writing (#584). The setup wizard's commit takes the same two claims before it
  seeds its staged bodies, so its three-file replace merges with another process's change instead
  of replacing it.

## [0.3.0] - 2026-11-09

The 0.3.0 quality release: a fresh install gets one guided setup path, a configured install gets a re-runnable entry menu, each model can route to its own native API family, and the decision layer's native System One transport lands behind the existing seam. The release also carries every rc.1 review fix, the rc.2 proof pass, the rc.3 proof pass, and the docs/spec agreement work the milestone asked for. The rc sections below record every change; highlights of the line:

### Added

- **The setup wizard.** A fresh interactive install opens one nine-step walk — provider, credential,
  connection test, model, a minimal model check, chat profile and thinking, optional fast and
  decision profiles, the decisions layer, and a summary. Nothing is written before the summary
  confirms, `Esc` writes nothing, an environment key is offered before typing one, and a skipped
  model check never counts as verified. `lunate setup` runs the same walk non-interactively from
  explicit flags and exits 2 naming the answer that only interaction can supply; `/setup` opens the
  full walk on a first run and an entry menu (add a provider, add a profile, change the chat profile,
  edit decisions, walk everything) on a configured install (#524).
- **Provider API families.** A provider entry carries one base URL per family — `openai-chat`,
  `openai-responses`, `anthropic-messages` and `google` — and a model's family comes from the
  profile, discovery or the catalog. Custom providers can carry literal or templated headers
  (`{session.id}`, `{run.id}`, `{lunate.version}`) and choose where the credential goes (`bearer`,
  `x-api-key`, a named header or a query parameter); the value is never part of a header template.
  The OpenAI Responses and Anthropic Messages paths are wired, and an Anthropic-compatible custom
  provider is accepted (#474, #484, #490, #495, #498).
- **Google Gemini directly.** The Google family ships with its native SDK adapter, per-family base
  URL and query-string credential placement, so a Gemini model can run without an OpenAI-compatible
  proxy (#474, #500).
- **OpenCode Go routes each model to its native API.** Discovery reads
  `https://opencode.ai/inference/go/v1/models`, and a request goes to the model's declared API
  family — Chat Completions, Responses, Anthropic Messages or Google — with the session header
  captured on the request (#473).
- **Native System One decisions.** `systemone` is the fifth provider family, served by a native
  decision transport rather than an `IChatClient`. It adds the four question kinds (noul, choice,
  score, box), confidence computed from the distribution, confidence-gated routing, atomic approval
  questions, provider-reported decision cost, exact-version profile pinning, request limits and
  `429`/`529` backoff. Jev-1.14 is preset on OpenRouter, Jev-1.13 on OpenCode, and provider quirks
  (criteria shape, image-only headers) stay preset data (#487).
- **Thinking per profile.** A profile's `reasoningLevel` seeds every session that uses it;
  `/thinking` changes the current session only, while `/settings thinking` and the wizard persist
  the profile. An unsupported model refuses the level by name instead of silently accepting it
  (#476).

### Changed

- **Tool processes no longer inherit provider API keys.** Every preset `KeyVariable` and its alias,
  plus each configured custom provider's `env:` reference, is stripped from a tool child's environment
  on all platforms, including Windows, where the spawn built its own environment; the user's own
  variables are untouched. An explicit pass-through list for named variables is #642 (0.4.0).
- **MCP stdio child environment is allow-listed.** A stdio server no longer inherits the session
  environment minus Lunate's known credential values (the 0.2 behaviour of #449/#455); it receives
  exactly the base set the shared `EnvironmentScrubber` builds — `PATH`, `HOME`/`USERPROFILE`,
  `SystemRoot`, `TEMP`/`TMP`/`TMPDIR`, `LANG` — plus its own declared `env` map and nothing else,
  configured or not (#472). The shared scrubber is annotated with the reason for each base entry,
  and a source-scan test keeps it the only child-environment code path.
- **Question suggestions stay interactive.** The suggestion consumer is wired only where a person
  answers; print mode and ACP have no surface to attach one to (#446).
- **CI: one platform job, and PowerShell only when it can break.** The platform-independent checks
  run once on Linux; the Windows PowerShell leg is path-filtered by a deny-by-default change
  detector and skips when the platform job already proved the same checks (#435).
- **The inert `McpServerOptions.WithheldCredentialValues` option is removed** from
  `Lunate.Protocols`; the allow-list scrub is the only child-environment path (#483).

- **`decisions.approvalsThreshold` is a confidence.** The key now carries what the spec always said it
  did: the confidence a risk signal's chosen answer must reach to escalate. The default `0` is the
  `2t − 1` form of the shipped `0.5` probability gate, so behaviour is unchanged unless the key is
  set; an explicit `0.5` now means a `0.75` probability of the risk (#573).

### Fixed

- **Setup and settings.** The wizard now persists the chosen region, honours `--api-family` for presets, runs the decision-profile model check, refuses a thinking level that conflicts with an existing `reasoningBudget`, and merges a re-run profile instead of replacing it (#568, #569, #570, #579, #580).
- **Runtime and providers.** `--no-session` with a `{session.id}` header resolves an ephemeral id; Anthropic prompt caching and turn merge follow the resolved family; a model/profile switch re-seeds thinking; a discovered endpoint survives profile resolution; the Windows MCP child environment includes `PATHEXT`, `ComSpec`, `APPDATA` and `LOCALAPPDATA` (#565, #571, #598, #599, #600).
- **Decisions.** Failed adapter attempts still record their usage; question-suggestion and extension decisions record usage and cost; the provider cost is persisted and survives `--resume`; typed transport errors reach the operator; approval state carries the untrusted arguments once; `approvalsThreshold` is confidence; a shadow capability failure records the failure and leaves the call unchanged; discovery refuses a scheme or port redirect (#559–#562, #572, #573, #558, #563).
- **Docs and specs.** `systemone` is the fifth API family everywhere; the architecture map and `AGENTS.md` record the 0.3 project graph; the guide no longer documents a `timeout_s` argument, `/shell` command or `shell` setting, and names `output.toolResultLimit` correctly (#574, #575, #577).

### CI

- The macOS `perf` leg runs on release events only; pull-request verify shards keep the startup budget, and gate self-tests retry once with a flake ledger.

## [0.3.0-rc.3] - 2026-11-08

Proof-pass fixes on top of rc.2, found by a real phone session over SSH as well as by CI.

### Fixed

- **Only the credential prompt masks.** The wizard, `/auth` and `/login` were masking every input, so a
  typo in a profile name hid behind asterisks and only showed up in the summary. Provider, endpoint,
  model id, profile name, region and descriptions echo normally; a secret's plaintext still never
  reaches a frame (#617).
- **The model check sends what the session sends.** The check built its client on a path of its own and
  reported `HTTP 400 — Model is unavailable` for a profile whose session then ran fine, because the
  request carried the provider-qualified id in the model field. It now builds through the production
  path (profile → provider → family → client), with a test asserting the check's request and the first
  session request are identical except the prompt (#613).
- **`/quit` during a running turn** cancels the turn and exits, per the in-force tui spec (#635).
- **SIGTERM and SIGHUP restore the terminal** before exit, so a killed session no longer leaves the
  terminal raw (#636).
- **Esc and Ctrl+C cancel a running tool call**, including a long `dotnet test`: a lone Esc byte is
  recognised after a short timeout because mobile terminals send it that way, the process tree is
  terminated, the tool result is recorded as cancelled by the user, and the live area shows
  `esc to interrupt` while a run is in progress (#621).
- **Repeated lines at narrow width.** The live area counted a wrapped line as one row, so every redraw
  left its overflow behind — a wizard walk at 40 columns printed the same notice 10–20 times (#617).
- **Skills notices** are setting-only and go to stderr: an over-limit description warns without
  disabling the skill, and an unknown context window means no threshold and the full index (#631).

### Changed

- **Tool processes no longer inherit provider API keys.** Every preset `KeyVariable` and its alias,
  plus each configured custom provider's `env:` reference, is stripped from a tool child's environment
  on all platforms — including Windows, where the spawn built its own environment. The user's own
  variables are untouched. An explicit pass-through list for named variables is #642 (0.4.0).

### Added

- **OpenCode Go / Jev.** The systemone family joins the opencode-go preset with `jev-1.13` pinned, and
  the wizard prints one line when it offers it: billed to the pay-as-you-go balance, not the Go plan
  (#618).

## [0.2.1] - 2026-11-02

Security: the single-file binaries bundle the .NET runtime, so a runtime advisory reaches users
through the installer, not through their own SDK. 0.2.0 was built with SDK 10.0.402 → runtime
10.0.13; this release builds with SDK 10.0.403 → runtime **10.0.14**, the out-of-band servicing
release for **CVE-2026-111497** (Brotli decoder). No Lunate code changes.

## [0.2.0] - 2026-11-02

The first stable release of the 0.2 line. Its contents are the two candidates' entries below —
[0.2.0-rc.1] and [0.2.0-rc.2] — which record every change, and the fixes that landed after rc.1 was
cut are in the rc.2 section. Highlights of the line:

- **Bash guard**: every command runs inside an OS sandbox (Seatbelt on macOS, bubblewrap/Landlock on
  Linux), with the guard's state in the header and a probe that proves it works.
- **Decision layer**: one optional profile, four consumers (approvals, routing, the decide tool,
  question suggestions), the same gate in the TUI, print mode and ACP.
- **Provider store and profiles**: providers and credentials live in user scope only; a project may
  reference them, never define one.
- **Session work**: fork/clone with images and redaction, an owner-only state directory, and a
  history that stays consistent under concurrent appends.
- **Extensions**: single-file extensions with `#:package`, remote (out-of-process) extensions, a
  self-contained template, and a published contract at `1.15.0`.
- **MCP**: stdio children keep the environment they had, minus the credential values Lunate itself
  knows unless the server's own `env` map names them.
- **Docs**: a configuration reference generated from the settings schema, and a gate that loads every
  tagged config example through the real parser.

## [0.2.0-rc.2] - 2026-11-02

The third candidate. The decision layer ships behind one settings block, and the external review's
security findings are closed: control bytes cannot reach the terminal from a model or a tool, session
state and recordings are owner-only, and a branched session no longer writes back what its source file
had redacted.

### Added

- The decision layer. One `decisions` block in `settings.json` names the profile that decides, then
  opts into any of four consumers: approvals (`off`, `shadow`, `enforce`, with `approvalsThreshold`
  deciding how certain a deny must be), routing (`off`, `shadow`, `enforce` over `routingProfiles`),
  the information-only decide tool, and display-only suggestions beside a question's top option. A
  decision can only tighten an approval, never grant one; without `profile` the layer stays off;
  with no user present an `enforce` deny stands; an escalation may override a remembered
  reject-always. The same gate runs in the TUI, print mode and ACP (#398, #399, #400, #402, #410,
  #444, #458, #443). Settings are JSON only, and `docs/configuration.md` is generated from the
  schema that parses them.

### Fixed

- Text bound for the terminal is scrubbed at every render boundary — live frame, committed markup,
  tool output, diffs, the trust prompt, the select list, the git branch footer and bracketed paste —
  so an OSC 52 clipboard write or an OSC 8 link in a model's or tool's output renders as inert text
  instead of executing in the terminal (#447).
- Session history and recordings are created owner-only (0600 files, 0700 directories), and a file
  left world-readable by an older build is narrowed the next time it is written (#448).
- A forked session file is redacted like its source and carries that session's image blobs, so a
  fork resumes instead of failing on the first request; a fork fails loudly when a blob is missing
  rather than producing a session that can never resume (#438).
- The four session history lists stay consistent when an append throws, so the next turn builds a
  request instead of crashing with an out-of-range index (#441).
- The bash guard denies a target that does not exist yet without creating it first, and reports
  Landlock as `unavailable` rather than claiming a sandbox it does not have (#437).
- A release candidate is created as a prerelease, and the pack dry run refuses `/`, the home
  directory, the repository or its ancestors instead of deleting them (#434).
- Stdio MCP children keep inheriting Lunate's environment so existing setups continue to work, but
  credential values Lunate knows (provider preset and provider-store `env:` values, auth-store keys,
  extension secrets and configured MCP `env` values) are removed unless the server's own `env` map
  declares that variable. A declared `${VAR}` still resolves from Lunate's environment (#449, #455).

## [0.2.0-rc.1] - 2026-11-01

The second release: the extension contract becomes a published surface, the bash guard lands on macOS
and Linux, and the tool gains a pack-only gate that proves every package version before a tag does.

### Added

- The bash guard: a bash command is wrapped in an OS-level deny that refuses writes under the state
  root (`LUNATE_HOME`) and the install prefix and read-denies `auth.json` — `sandbox-exec` on macOS,
  bubblewrap on Linux with `setpriv`'s Landlock rules as the fallback, Windows reported unsupported
  rather than run unconfined silently. The mechanism is probed once per session, so a restricted
  setup (Ubuntu 23.10+'s AppArmor user-namespace restriction) is detected and reported, never
  assumed away (#241).
- The interactive session checks GitHub Releases at most once a day, in the background, and names a
  newer release as one dim linked line in the welcome header (`v0.2.0 available · changelog`). The
  answer is cached under the state root for 24 hours; the request carries no telemetry beyond
  `User-Agent: lunate/<version>`. Opt out with `updateCheck: false` or `LUNATE_UPDATE_CHECK=0`;
  `--offline`, print mode, ACP and CI never check (#238).

### Fixed

- A follow-up queued in the instant a turn ended could be left behind: the turn's drain found the
  queue empty and the queueing continuation read the turn as still running, so neither started the
  entry — it sat in the queue until another turn ended, though the spec says a queued message runs
  when the turn completes. Taking the queue's head and releasing the turn now happen in one step
  under the gate the enqueue path holds too, so the queue and the turn can no longer both leave the
  entry to the other, and a handed-off turn can no longer clear the new turn's run handle.
- The `lunate` tool package shipped its nuget.org page with no licence and no rendered readme:
  `0.1.0` packed with "License missing" and "Readme missing" while the extension package carried
  both. The tool's project now declares the MIT expression, packs the repository README at the
  package root, and names its project and git repository, and
  `scripts/check-package-metadata.sh` — run by the verify gate on both shipped packages and by the
  pack job before the push — opens the packed `.nupkg` and fails when it loses one of the three.
- The slow-hook warning accused an extension of time the machine spent. A dispatch was timed with a
  wall clock around the handler, so a loaded thread pool — where a queued continuation waits for a
  worker — inflated the number: a hook whose own work is nothing reported 648–1392 ms past a 20 ms
  threshold. A crossing is now only called slow when the pool is not the reason it crossed: while
  more work waits for the pool than it has workers, the dispatch is counted but never feeds the
  maximum, the slow count, the warning or the warn-once latch, so a loaded machine cannot name an
  extension for the scheduler's delay and the first crossing on an idle machine still warns.
- A code-mode run that produced nothing at all was reported as "The script timed out", which hid
  the cause. A run that never reached the `hello` handshake now says so, naming the runtime, the
  elapsed time and the missing handshake, and every failure path (timeout, runtime that died, failed
  script) reports the child's exit code and stderr. `StructuredContent` carries `helloSeen` and
  `elapsedMs`, so a loaded runner's slow spawn is visible instead of masquerading as a slow script.
- Three `CodeModeExtension.Tests` cases failed together on a loaded Windows runner: the `node`
  child was started and stayed silent past the 30 s default deadline, so the invitation, the bridged
  ask and the pid never arrived. The tests that are not about the deadline now run with a ceiling
  (120 s) rather than the product default, the kill test yields once so its pid frame is flushed
  before the script blocks the event loop, and an empty pid or ask fails with the run's own report
  instead of a bare assertion.
- The release smoke waits for nuget.org to index the tag's extension package before installing it —
  polling the flatcontainer index, the package content and the registration resource under one
  ten-minute budget — instead of retrying the install five times into the lag. `v0.1.0`'s smoke went
  red on all three operating systems because the package had been pushed but not yet indexed; an
  exhausted budget now fails naming the version and the state of each feed resource, which tells a
  missing package apart from a slow feed.

## [0.1.0] - 2026-10-27

The first stable release. It is `0.1.0-rc.2` plus one fix found on a loaded runner: `ProcessRunner`
abandoned a child's stdout when a write to its stdin hit a closed pipe, so a child that exited while
an answer was in flight looked like one that never answered.

A release candidate is not `latest`, so both installers resolve this build when no version is given.
The `lunate` tool and `Lunate.Extensions.Subagents` publish from the same tag.

## [0.1.0-rc.2] - 2026-10-27

### Added

- The subagents extension ships beside the tool as `Lunate.Extensions.Subagents` — an officially
  supported extension, not a sample. `lunate install Lunate.Extensions.Subagents` installs it from
  NuGet, `lunate packages` lists it with its entry point and API version, `lunate packages --verify`
  recomputes the install record, and `lunate uninstall` removes it. The release smoke proves that
  path from the published feed on all three operating systems.

### Fixed

- A hyphenated tag is published as a prerelease and kept out of `latest`. `v0.1.0-rc.1` published
  as a full release, so `latest/download` — what both installers use when no version is given —
  served a candidate.
- `A_space_after_the_command_closes_the_list` read the input line and the autocomplete list between
  the two writes of one handler, and failed on a loaded runner. The test now waits for the list to
  follow the edit.

## [0.1.0-rc.1] - 2026-10-27

The first release candidate. It exists so the install channels and the recorded media can be
verified against a real, versioned build; the first stable release is `0.1.0`.

### Added

- A native terminal coding agent in one self-contained binary, with an interactive session,
  a live area that keeps the transcript while tools run, prompt editing in `$EDITOR`, and
  session resume and fork.
- C# depth without a language server: `cs_diagnostics`, `cs_find_symbol`, `cs_find_references`,
  `cs_outline` and `cs_rename` from Roslyn, offered only in a C# workspace.
- Extensions in C#: whole packages from NuGet, or a single `.cs` file that declares its tools and
  dependencies, is approved once, compiled and loaded into the running session. Tools, commands,
  hooks, TUI renderers and widgets, MCP servers, model providers and skills all come from the
  same public API, and `Lunate.Roslyn` is the flagship extension built only on it.
- Open protocols: an MCP client, an ACP server for editors, `AGENTS.md` project rules and
  `SKILL.md` skills.
- A trust boundary with a visible approval panel: every write and command asks, edits show their
  diff, a repository asks once, and calls that would extend their own trust (or write the state
  root) always ask. `--yolo` turns the panel off and says so.
- `--print` and `--json` for scripting a run, with a priced footer when the provider reports cost.

### Security

- The approval panel is the boundary: `--yolo` removes it, and a process running with the user's
  shell can write the state root. There is no sandbox in this release; 0.2 adds a bash guard
  profile for macOS and Linux.

[0.1.0]: https://github.com/wdaniel1993/lunate/compare/v0.1.0-rc.2...v0.1.0
[0.1.0-rc.2]: https://github.com/wdaniel1993/lunate/compare/v0.1.0-rc.1...v0.1.0-rc.2
[0.3.0]: https://github.com/wdaniel1993/lunate/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/wdaniel1993/lunate/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/wdaniel1993/lunate/compare/v0.1.0...v0.2.0
[0.2.0-rc.2]: https://github.com/wdaniel1993/lunate/compare/v0.2.0-rc.1...v0.2.0-rc.2
[0.2.0-rc.1]: https://github.com/wdaniel1993/lunate/compare/v0.1.0...v0.2.0-rc.1
[0.1.0-rc.1]: https://github.com/wdaniel1993/lunate/releases/tag/v0.1.0-rc.1
