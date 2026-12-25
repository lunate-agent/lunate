# Settings reference

Every key the settings parser accepts, and only those keys. The table below is generated from
[`src/Lunate.Coding/settings-schema.json`](../src/Lunate.Coding/settings-schema.json) — the same
file the store's `SettingsSchema` table reads and tests pin to the parser's own literals — so it
cannot list a key the store refuses. Edit the schema, then run `scripts/docs-sync` to regenerate;
`--check` fails a stale page. How to configure a session — decision profiles, provider entries and
the rest of the file — is in [configuration](configuration.md).

The store reads user settings from `~/.lunate/settings.json`. A project may carry settings in
`.lunate/settings.json` at the workspace root, where a different scope applies: user settings
accept every key, while a project file may carry only the keys scoped `user, project` below —
model profiles, their usage assignments, the limits it may *lower*, never raise, and the print
overlay's explicit selection. Project settings may reference user providers and define profiles on
them, but they can never define providers, endpoints or credential references: credentials and
endpoints are user-owned, so a repository cannot redirect them. Decision consumers are enabled by
the user only.

`*` in a key stands for a chosen id — a provider id, a profile name, a binding id or a meter
overlay layer name. Defaults
shown are the documented defaults the store applies when a key is missing.

<!-- docs-sync: settings -->
| Key | Type | Default | Scope | Description |
| --- | --- | --- | --- | --- |
| `approval` | string | ask | user | The approval policy: `ask` sends writes, edits and commands to the approval flow; `auto-edit` runs file writes and edits and still asks for commands. `LUNATE_APPROVAL` overrides it. Values: `ask`, `auto-edit`. |
| `bashGuard` | boolean | true | user | Guards bash commands against edits outside the trusted working directory. There is no environment-variable override. |
| `decisions.approvals` | string | off | user | The approval-gate consumer; a deny recommendation reaching `approvalsThreshold` escalates the ask when `enforce`. Decision consumers are enabled by the user only. Values: `off`, `shadow`, `enforce`. |
| `decisions.approvalsThreshold` | number | 0 | user | A finite confidence from 0 through 1: what a risk signal's chosen answer must reach to escalate the approval ask. Confidence, not probability, is the scale; 0 is the shipped 0.5 probability gate (confidence = 2 x probability - 1). |
| `decisions.profile` | string | unset | user | The decision profile the layer runs on; without it the layer is unavailable and nothing is offered, never erroring. |
| `decisions.questions` | string | off | user | Adds a probability marker beside the top option of a question; always display-only, the user still chooses. Values: `off`, `suggest`. |
| `decisions.routing` | string | off | user | The model-routing consumer; applies the most probable profile only when its confidence meets routingMinConfidence, otherwise keeps the configured chat profile. Values: `off`, `shadow`, `enforce`. |
| `decisions.routingMinConfidence` | number | 0.5 | user | A finite confidence threshold from 0 through 1; routing changes the configured chat profile only at or above this value. |
| `decisions.routingProfiles` | string array | [] | user | Two to 255 unique configured profile names the router may select among; routing requires at least two. |
| `decisions.tool` | string | off | user | Offers the `decide` tool in the interactive session and ACP, only when `decisions.profile` resolves as well; a print run never declares it because its tool set is exactly `read`, `write`, `edit` and `bash`. Values: `off`, `on`. |
| `environment` | string | unset | user | The container environment process-backed tool commands run in: `docker:<image>` or `podman:<image>`; unset keeps host execution. The workspace is mounted at its host absolute path, while the state root, install prefix and `auth.json` are never mounted. `--env` overrides it for the run; `--acp` refuses a saved selection instead of running tool commands on the host. There is no environment-variable override. |
| `favorites` | string array | [] | user | The ordered favourite model ids, at most eight unique entries; schema 2 and later. |
| `maxCost` | number | unset | user | The cumulative cost ceiling of a session in US dollars; off when unset. A resumed session seeds its spend from its recorded usages. A cost limit over a model the catalog cannot price refuses to start unless `--allow-unpriced` is passed. Print mode can override it with `--max-cost`. |
| `maxSteps` | integer | 50 | user | The maximum number of model calls in one run; defaults to 50. `--max-steps <n>` overrides it for the invocation. |
| `maxTime` | integer | unset | user | The wall-clock ceiling of one run in seconds; off when unset. Print mode can override it with `--max-time`. |
| `meter.enabled` | boolean | false | user, project | Whether the model-context meter runs: when on, the model sees steps used/remaining, the turn's spend and the run's elapsed time on every call. Off by default, so an unconfigured request is byte for byte the unmetered one; select it here, in the project's settings or through a `meter.overlays` row for the run's class or mode. The TUI meter is the separate `meter.footer` key. |
| `meter.footer` | boolean | true | user, project | Whether the status footer shows the meter segment: the person sees the same steps used/remaining, spend and elapsed time the model-context meter renders, even while `meter.enabled` leaves the request unmetered. On by default. A project file may set it too, and its value replaces the user's. |
| `meter.overlays.<id>.class` | string | unset | user, project | The prompt class one `meter.overlays` row applies to; any other value is refused at load so a typo cannot silently never apply. A row names a class, a mode or both and applies only to a run matching every axis it names; the run's class is `promptClass` of the chat profile the run selected, defaulting to `standard`. Values: `frontier`, `standard`, `small`. |
| `meter.overlays.<id>.enabled` | boolean | unset | user, project | The model-context meter's on/off one `meter.overlays` row sets, replacing the earlier value of that field. The row composes after the shipped table and after `meter.enabled`, so the person's narrower row corrects their own default; a project's rows compose after the user's. The footer's switch is `meter.footer`, not an overlay field. |
| `meter.overlays.<id>.mode` | string | unset | user, project | The mode one `meter.overlays` row applies to; any other value is refused at load. A mode row applies to every run launched in that mode, so a settings file can give print mode its own meter text. Values: `interactive`, `print`. |
| `meter.overlays.<id>.text` | string | unset | user, project | The meter's text template one `meter.overlays` row sets, with the same placeholders and the same validation as `meter.text`. The row composes after the shipped table and after `meter.text`, so the person's narrower row corrects their own default; a project's rows compose after the user's. |
| `meter.text` | string | [meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed} | user, project | The meter's text template, rendered by both layers. The placeholders `{steps}`, `{max}`, `{remaining}`, `{spend}` and `{elapsed}` are replaced culture-invariantly; any other placeholder is refused at load. A class or mode overlay can set its own text; the person's own `meter.overlays` row for the run's class or mode or this key replaces the shipped text. A project file may set it too, and its value replaces the user's. |
| `model` | string | unset | user | The default model id. `LUNATE_MODEL` overrides it. |
| `notify` | boolean | false | user | Sends a desktop notification when a long interactive turn ends while the terminal window is not focused. Off by default; `--notify` enables it for one run. A failed notification never changes the turn's result. |
| `notifyMinSeconds` | integer | 10 | user | The minimum turn duration in seconds before a desktop notification is sent; 0 removes the threshold. Has no effect unless `notify` or `--notify` enables notifications. |
| `output.spillThresholdTokens` | integer | 2000 | user, project | The estimated-token threshold (UTF-8 bytes / 4) above which a tool result is spilled. A project file may lower it, never raise it. `LUNATE_TOOL_SPILL_THRESHOLD` overrides it. |
| `output.toolResultLimit` | integer | 30000 | user, project | Characters of one tool result before truncation. A project file may lower it, never raise it. `LUNATE_TOOL_OUTPUT_LIMIT` overrides it. |
| `printOverlay` | boolean | false | user | Composes the `print` mode overlay into a `-p` run's system prompt: the run is unattended and stops when the fix is verified. Off by default, so a print run composes the base bytes until this row turns the layer on; an interactive session and ACP never compose it. The layer changes prompt text only — the withheld tool set is the mode's own. User scope only: a cloned repository must not change the prompt the run composes, so a present project settings row is ignored with a warning and never selects the layer. There is no environment-variable override. |
| `profiles.<id>.apiFamily` | string | unset | user | The API family the model must resolve to (`openai-chat`, `openai-responses`, `anthropic-messages`, `google` or `systemone`); it wins over discovery and the catalog and selects one of the provider's own URLs. User scope only. |
| `profiles.<id>.capabilities.apis` | string array | unset | user | API identifiers the profile declares itself able to speak; open strings, unknown facts stay allowed. User scope only. |
| `profiles.<id>.capabilities.features` | string array | unset | user | Feature names the profile declares supported; open strings, unknown facts stay allowed. User scope only. |
| `profiles.<id>.capabilities.inputModalities` | string array | unset | user | Input modalities the profile declares supported, for example `text` or `image`; open strings. User scope only. |
| `profiles.<id>.capabilities.outputModalities` | string array | unset | user | Output modalities the profile declares supported; open strings. User scope only. |
| `profiles.<id>.contextWindow` | integer | unset | user, project | The profile's context window in tokens; a project profile may lower an already-set value, never raise it. |
| `profiles.<id>.description` | string | unset | user, project | A short user-written description used as this routing option's criteria; missing descriptions are allowed but reduce routing quality. |
| `profiles.<id>.maxOutput` | integer | unset | user, project | The profile's maximum output tokens; a project profile may lower an already-set value, never raise it. |
| `profiles.<id>.model` | string | unset | user, project | The catalog model id the profile selects; required. |
| `profiles.<id>.promptClass` | string | standard | user, project | The system prompt class the profile composes: `frontier`, `standard` or `small`, selecting the shipped class overlay added on top of the base prompt. Selecting `small` composes the overlay that says to find the file that owns a prose answer first and, before reporting a task done, to re-read the changed file or run the narrow check that demonstrates the change, say which evidence was used, and say what was not verified when no check is available. Absent resolves to `standard`, which ships no overlay and composes neither instruction. A class changes prompt text only, never the tool set, a limit or the session format. A `meter.overlays` row's `class` axis matches this class. Values: `frontier`, `standard`, `small`. |
| `profiles.<id>.provider` | string | unset | user, project | The provider entry the profile selects; a project profile may only reference a user provider, never define one. |
| `profiles.<id>.reasoningBudget` | integer | unset | user, project | The profile's reasoning budget in tokens. |
| `profiles.<id>.reasoningLevel` | string | unset | user, project | The profile's reasoning level. |
| `profiles.<id>.temperature` | number | unset | user, project | The profile's sampling temperature; a finite number. |
| `projection.batchTurns` | integer | 4 | user | Model turns between request-time projection rewrites. `LUNATE_PROJECTION_BATCH_TURNS` overrides it. |
| `projection.maskErrorTurns` | integer | 32 | user | The mask window for error tool results, in model turns; must be at least the success window. `LUNATE_PROJECTION_MASK_ERROR_TURNS` overrides it. |
| `projection.maskTurns` | integer | 8 | user | The mask window for successful tool results, in model turns. `LUNATE_PROJECTION_MASK_TURNS` overrides it. |
| `providers.<id>.baseUrl` | string | unset | user | The endpoint's base URL: absolute and https, or http only for a loopback host. The shorthand for `baseUrls` under the entry's default family; both together must name the same URL. Definitions live in user settings only. |
| `providers.<id>.baseUrls` | object | unset | user | One base URL per API family, keyed by family name (`openai-chat`, `openai-responses`, `anthropic-messages`, `google`, `systemone`); a custom entry declares exactly one. Definitions live in user settings only. |
| `providers.<id>.catalogName` | string | unset | user | The display name the model picker shows for the endpoint. |
| `providers.<id>.credentialPlacement` | string | bearer | user | How the credential is sent: `bearer`, `x-api-key`, `header:<name>`, `header:<name>;scheme=<scheme>` (for example `header:Authorization;scheme=Token`) or `query:<name>` (or the equivalent object form). Definitions live in user settings only. |
| `providers.<id>.headers` | object | unset | user | Headers sent with every request: literal values, `auth:`/`env:`/`helper:` references, or templates over `{session.id}`, `{run.id}` and `{lunate.version}`. Definitions live in user settings only. |
| `providers.<id>.model` | string | unset | user | The model id requests use through the endpoint unless a selection overrides it. |
| `providers.<id>.modelsUrl` | string | unset | user | The models/discovery URL; absent means discovery derives `{base URL}/models`. Discovery never leaves the URL's host. Definitions live in user settings only. |
| `providers.<id>.region` | string | unset | user | The provider's region metadata: `eu`, `us` or `local`. Preserved as metadata; it never routes data or enforces a region policy. Definitions live in user settings only. |
| `roslyn.maxLoadedWorkspaces` | integer | 2 | user | C# workspaces kept loaded across roots; a further root's load evicts the least-recently-used one. Never `unlimited`. |
| `schemaVersion` | integer | 2 | user, project | Required; 1 or 2 are readable, 2 is written. |
| `skills.indexBudget` | number or 'unlimited' | unset | user | The skills index budget in estimated tokens: a positive integer overrides the computed thresholds (soft 2%, hard ceiling 5% of the model's context window) with one budget whose overflow follows the hard-ceiling behaviour; the literal `unlimited` indexes every skill with no notice and no warning at any size. Unset keeps the computed thresholds, which derive from a known context window; when the window is unknown both thresholds are disabled (the complete index, no notice, no warning) unless this key applies. There is no environment-variable override. |
| `startupHeader` | boolean | true | user | Prints the welcome header when a session starts. `LUNATE_STARTUP_HEADER` overrides it. |
| `subagents.concurrency` | integer | 4 | user, project | Concurrent child runs in one tree, or `unlimited`. A project file may lower it, never raise it. `LUNATE_SUBAGENTS_CONCURRENCY` overrides it. |
| `subagents.tokenBudget` | integer | 100000 | user, project | Tokens per child run, or `unlimited`. A project file may lower it, never raise it. `LUNATE_SUBAGENTS_TOKEN_BUDGET` overrides it. |
| `subagents.treeTokenBudget` | integer | 500000 | user, project | Tokens per top-level run tree, or `unlimited`. A project file may lower it, never raise it. `LUNATE_SUBAGENTS_TREE_TOKEN_BUDGET` overrides it. |
| `thinking` | string | off | user | The session thinking level; `/thinking` changes it per session. Values: `off`, `low`, `medium`, `high`. |
| `thinkingFull` | boolean | false | user | Commits the full reasoning text instead of the collapsed thought line. |
| `toolDetails` | string | collapsed | user | How much of a tool call the scrollback commits: the header line only, or the header with the bounded output excerpt and diff panel. `LUNATE_TOOL_DETAILS` overrides it. Values: `collapsed`, `expanded`. |
| `toolEnvironment.passthrough` | string array | [] | user | Exact environment variable names to admit into tool processes after the inherited environment's credential denies (the provider keys Lunate resolved and every name shaped like a credential); a listed name the parent does not hold stays absent. An admitted variable is reachable by the model through tool processes: the model can read it from a command it runs. The admitted names are listed at session start. No wildcards, prefixes or patterns. A name that is also a Lunate credential name is admitted with one startup warning; a name only the credential-shape rule withholds is admitted with the same notice and no warning. `Scrubbed` extension hosts are unaffected. User scope only: a project settings file may not carry the key. There is no environment-variable override. |
| `tools.extra` | string array | [] | user | Optional search tools to register beside the core set; empty means none. `LUNATE_EXTRA_TOOLS` overrides it. Enabling `semantic_search` uploads the workspace's indexed file text to the embeddings provider the `usages.embeddings` profile names, and `tools.semanticSearch.maxChunks` bounds how much of the workspace is indexed. Values: `grep`, `find`, `ls`, `semantic_search`. |
| `tools.nativeSearch` | boolean | false | user | Explicit opt-in for provider-native web search: when on and the chat model's capability features include `web_search`, the request declares the provider's built-in search and does not declare the local `web_search`; the search is billed and attributed to the chat call. Off by default because a native search cannot be approved per call; a project settings file may not carry the key. There is no environment-variable override. |
| `tools.semanticSearch.maxChunks` | integer | 2000 | user | The cap on indexed chunks for files other than Markdown, in deterministic path order; Markdown keeps its own 20,000-chunk budget. A result whose index hit the cap says the index is incomplete. User scope: a project settings file may not raise it. There is no environment-variable override. |
| `tools.webSearch.backend` | string | duckduckgo | user | The local `web_search` backend: `duckduckgo` (the zero-config default, no key), `searxng` (your own instance, named by `tools.webSearch.url`), `brave` or `tavily` (an API key reference in `tools.webSearch.credential`). A backend is a tool setting, not a model usage. There is no environment-variable override. Values: `duckduckgo`, `searxng`, `brave`, `tavily`. |
| `tools.webSearch.credential` | string | unset | user | The backend's credential as an `auth:<name>`, `env:<VARIABLE>` or `helper:<name>` reference, resolved when a search is sent and never a literal secret in the file. Required by `brave` and `tavily`, optional for `searxng`, refused by `duckduckgo`; the referenced `env:` name is stripped from tool child processes. There is no environment-variable override. |
| `tools.webSearch.url` | string | unset | user | The SearXNG instance base URL: absolute https, or http only for a loopback host. Required by the `searxng` backend and refused by the others. There is no environment-variable override. |
| `tui.fullscreen` | boolean | false | user | Starts the interactive session in the full-screen workspace. |
| `tui.keys.<id>` | array of key specs | unset | user | A binding id (see the keybindings reference) remapped to its declared keys, persisted so it survives a restart. |
| `tui.theme` | string | default | user | The theme applied to the transcript and status line: `default` and `dark` paint the shipped palette and keep the detected colour depth, `light` paints dark inks for a light-background terminal, `ansi16` names the sixteen colours, `mono` drops every attribute. A theme can only lower the depth, so `NO_COLOR` still wins; a theme file overlays the selected theme's tokens. Values: `default`, `dark`, `light`, `ansi16`, `mono`. |
| `updateCheck` | boolean | true | user | Checks GitHub Releases at most once a day and links a newer release's changelog. `LUNATE_UPDATE_CHECK` overrides it. |
| `usages.chat` | string | unset | user, project | The chat profile; the usage every other usage falls back to when unassigned. |
| `usages.compaction` | string | unset | user, project | The profile used to compact a session; used only when assigned. |
| `usages.embeddings` | string | unset | user, project | The embeddings profile: indexed and queried by the optional `semantic_search` tool. It must resolve to an `openai-chat` model that declares the `embeddings` API; when `semantic_search` is enabled and no such profile resolves, the startup fails with the reason instead of running without the tool. Enabling the tool uploads the workspace's indexed file text to this profile's endpoint (see `tools.semanticSearch.maxChunks` for the bound). |
| `usages.fast` | string | unset | user, project | The profile used where a fast model is wanted. |
| `usages.image` | string | unset | user, project | The image profile behind the `generate_image` tool. It must resolve to an `openai-chat` model that declares image output; otherwise the tool is not offered. |
| `usages.subagents` | string | unset | user, project | The profile child runs use. |
| `usages.vision` | string | unset | user, project | The vision profile: describes an image for a chat model that cannot see it. It must declare image input; otherwise the image refusal is unchanged. |
| `verify` | string | block | user | How staged writes behave when a write verifier refuses the content: refuse, write and report unverified, or skip verifier selection. File-only; no environment override. Values: `block`, `warn`, `off`. |
<!-- /docs-sync: settings -->

## Related

- [Configuration](configuration.md) — how to configure a session
- [Environment variables](environment-variables.md) — which variable overrides which key
- [Keybindings reference](keybindings.md) — the `tui.keys` entries
- [Models and providers](models-and-providers.md) — profiles and provider entries in practice
