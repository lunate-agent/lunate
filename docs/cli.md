# Command and option reference

This page answers which command and which flag a task needs, and the short answer is
`lunate --help` for the synopsis and this page for the same options with what each one does. Every
option here is compared with the `--help` output in both directions before the docs merge.

## Modes and commands

| Command | What it does |
| --- | --- |
| `lunate` | start the interactive session on a terminal ([Usage](usage.md)) |
| `lunate -p [--json] [--yolo] <prompt>` | run one prompt and print the final answer to stdout ([Print mode](print.md)) |
| `lunate --acp` | serve the Agent Client Protocol over stdio for an editor ([ACP](acp.md)) |
| `lunate --no-extensions …` | start any mode without loading extensions (their hooks, widgets and MCP servers are absent; configured `mcp.json` servers still run) |
| `lunate mcp roslyn` | serve the read-only Roslyn C# tools over stdio to another MCP client ([Roslyn MCP server](mcp-roslyn.md)) |
| `lunate --version` | print the version |
| `lunate --help` | show the synopsis and the launch options |
| `lunate doctor [--json]` | print the facts a bug report needs — version, OS and architecture, install channel, config and state paths, the bound home, provider and model, credential presence, container engines, the resolved bash guard with the notice a run would print, the tools a print run is offered with any configured tool it cannot register, terminal capabilities and the last update-check result — without a network request or a secret; `--json` prints one pasteable object, and a missing required path exits 1 ([Troubleshooting](troubleshooting.md)) |

<!-- run: help -->
```bash
lunate --help
```

## Set up and sign in

| Command | What it does |
| --- | --- |
| `lunate setup [flags]` | the setup wizard; every answer can be a flag: `--provider --endpoint --api-family --credential-placement --models-url --credential --key-stdin --model --profile --thinking --fast --as-decision --no-test --no-model-check --force`. Absent flags skip their step; `--no-test` sends no provider request; the summary prints to stdout and never a credential ([CI](ci.md)) |
| `lunate auth list` | list providers and whether each credential comes from the environment or the auth store |
| `lunate auth login <provider>` | store a key, prompted masked on a terminal or read from a pipe with `--key-stdin` |
| `lunate auth login --custom` | add an OpenAI-compatible endpoint (id, base URL, model, key; `https` or loopback `http`) |
| `lunate auth logout <provider>` | remove a stored key |
| `lunate auth status` | report the default provider and whether a credential exists |

[Models and providers](models-and-providers.md) owns the credential flow and the custom-endpoint
validation.

## Watch extensions and trust

| Command | What it does |
| --- | --- |
| `lunate extensions [--json]` | list discovered extensions with scope, state, load time and contributions; `--json` prints a machine-readable array and exits 1 when an extension fails to load |
| `lunate extensions build <id\|path> [--json]` | compile one single-file extension now |
| `lunate extensions reload <id\|path> [--json]` | reload one extension in the running session |
| `lunate cache prune [--json]` | delete the extension builds no discovered extension points at; an installed package's entry stays, because a reinstall is its repair ([single-file extensions](extensions/single-file.md)) |
| `lunate index status` | report this workspace's cached `semantic_search` index — the embeddings model, chunks, size, input token limit and path — without building one or sending a request |
| `lunate index clear` | delete this workspace's cached `semantic_search` index and nothing else; another workspace's cache and the workspace's own files are untouched ([Models and providers](models-and-providers.md)) |
| `lunate trust` | show this repository's trust records and pending project-extension, `mcp.json` and server decisions (exit 3 when pending) |
| `lunate trust --yes [--digest <sha>] [--json] [--clear]` | record exactly what it prints — for checkouts you control, never untrusted pull requests; gate CI with `--digest <sha>`; `--clear` removes this repository's records |

[Extension lifecycle and trust](extensions/lifecycle-and-trust.md) owns what a record covers and what
it does not.

## Install packages

| Command | What it does |
| --- | --- |
| `lunate install <package-id>[@<version>] [--project] [--dry-run] [--json] [--offline] [--force] [--yes]` | download, resolve and install a package's extension and skills; `--yes` is required inside a session |
| `lunate uninstall <package-id\|extension-id> [--force] [--json]` | delete exactly what an install's record lists, and nothing else |
| `lunate packages [--json] [--verify]` | list the installed packages this working directory can see |

[Installing packages](extensions/packages.md) owns the bundle manifest, both scopes and the install
record.

## Refresh and inspect the model catalog

| Command | What it does |
| --- | --- |
| `lunate --update-catalog [--output <path>] [--source <path-or-url>]` | fetch models.dev, map it through the one catalog mapper and write the managed cache (`~/.lunate/models.catalog.json`); `--output` writes the snapshot elsewhere, `--source` reads a local snapshot for offline use |
| `lunate --discover <name-or-url>` | list an OpenAI-compatible endpoint's models and print a `models.json` draft to stdout (nothing is written) |

[The provider reference](providers.md) owns the merge order and the catalog's shape.

## Find a past session

| Command | What it does |
| --- | --- |
| `lunate sessions search <query> [--json]` | find past turns by their text: one row per matching turn with the session id, the turn's timestamp, the session's `cwd`, the message text around the hit and the session file path; `--json` prints the same rows as a JSON array on stdout and the bound on stderr |

The search is a linear scan of the session store — no index, no cache, no second store — bounded to
the 200 most recently written session files, 8 MiB of message text and 20 matches; every run prints
that bound and whether it stopped there, and with `--json` that summary goes to stderr so stdout
stays one JSON array. It matches `user` and `assistant` turns only (not tool results or compaction
summaries), reads every file, writes nothing, treats the query as one case-insensitive phrase, skips
a malformed JSONL line and reports how many it skipped. A run with no match exits 0.

The interactive session's picker (`/resume`, `--resume`) has the same search as a field: typing a
query lists the matching turns, and confirming one resumes that session at the turn, so the
conversation continues from there. See [Long sessions keep their place](usage.md#find-the-turn-you-mean).

## Session and per-run options

These apply to the interactive session and to print mode.

| Option | What it does |
| --- | --- |
| `-c`, `--continue` | continue the newest session recorded for this working directory |
| `-r`, `--resume` | choose a session from the interactive picker; print mode cannot draw it, so use `--session` or `--continue` there |
| `--session <id\|path>` | load one session by id or file path |
| `--session-id <id>` | create the session with this id in this working directory, or continue it when it already exists: 1–128 characters from `A-Z`, `a-z`, `0-9`, `.`, `_` and `-`, starting with a letter or digit and without `..` |
| `--no-session` | run without writing a session file |
| `--model <id>` | use this model for the run (wins over settings) |
| `--thinking <level>` | `off`, `low`, `medium` or `high` for the run |
| `--tools <list>` | expose only these comma-separated tool names |
| `--extra-tools <list>` | enable optional search tools (`grep`, `find`, `ls`, `semantic_search`); an explicitly enabled `semantic_search` fails the startup with the reason when no `usages.embeddings` profile binds |
| `--no-tools` | expose no tools for the run |
| `--max-steps <n>` | stop the run after `n` model calls (default 50; overrides the `maxSteps` setting) |
| `--max-cost <usd>` | stop the run at this cumulative session spend |
| `--max-time <duration>` | stop the run at this wall-clock limit (`30s`, `5m`, `1h`) |
| `--allow-unpriced` | allow a cost limit over a model with no known price |
| `--env <engine:image>` | run process-backed tools in one `docker` or `podman` container: `docker:<image>` or `podman:<image>`, wins over the `environment` setting ([Run tool calls in a container](execution-environments.md)) |
| `--offline` | skip the daily update check for this run |
| `--notify` | send a desktop notification when a long interactive turn ends while the terminal window is not focused ([Usage](usage.md#notify-when-a-long-turn-ends)) |
| `--fullscreen` | run the session on the alternate screen; inline is the default ([Full screen](full-screen.md)) |
| `--theme <name\|path>` | paint with `default`, `dark`, `light`, `ansi16` or `mono`, or read the token file at `<path>` instead of the home `theme.json` ([Themes](themes.md)) |
| `--system-prompt <text>` | replace the composed system prompt wholesale, including the tool-call conventions: the caller owns them |
| `--append-system-prompt <text>` | append a section after the composed system prompt |

The session selection flags — `--continue`, `--resume`, `--session`, `--session-id` and `--no-session` —
are mutually exclusive with each other. In ACP the editor owns session creation, so they are usage
errors there. A launch that cannot start (unknown flags, an unknown `--model`, an unknown tool name, a
session id outside the grammar, or a print-mode session selection that does not resolve) exits 2.

A value may also be given as `--flag=value`, which is how a value that begins with `-` is passed. A
print-mode prompt may be written after `--`, which ends option parsing: everything after the marker
is the prompt, never a flag.

## Related

- [Usage](usage.md) — the interactive session the options configure
- [Run one prompt and exit](print.md) — print mode's contract and exit codes
- [Run Lunate inside an editor over ACP](acp.md) — the flags ACP refuses
- [Scripted setup, trust and unattended runs](ci.md) — the same commands in a pipeline
- [Configuration](configuration.md) — the settings file behind these flags
- [Settings reference](settings.md) — every settings key, generated from the schema
