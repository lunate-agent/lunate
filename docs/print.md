# Run one prompt and exit

This page answers how to run Lunate without a terminal, and the short answer is
`lunate -p "<prompt>"` plus `--json`: one prompt to completion, the final answer as the only thing on
stdout, diagnostics on stderr, and exit codes a script can branch on.

## Send one prompt

Print mode runs one prompt to completion without any interactive prompt. In default mode exactly the
final answer — the text of the last assistant message with content — is written to stdout, once at
the end; all diagnostics go to stderr, so redirecting stdout captures a clean answer.

<!-- run: no needs a model request -->
```bash
lunate -p "summarise what changed on this branch"
```

A prompt that begins with `-` would otherwise be read as a flag, so put `--` before it: everything
after the marker is the prompt, and nothing in it is parsed as an option.

<!-- run: no needs a model request -->
```bash
lunate -p -- "--not-a-flag"
```

The marker does not supply a prompt by itself: `lunate -p --` with nothing after it is the usual
missing-prompt usage error.

`--json` writes every event of the run as one JSON line instead of the answer, each carrying an
ISO-8601 UTC `timestamp` on the session record's clock and in non-decreasing order;
[the JSON event stream](json-events.md) owns that shape. With `--json`, a warning raised while the
run is composed — before its first event — is written to stderr and to the stream as a `warning`
line, so a script that keeps only stdout still records what a person would have read. A missing
prompt, an unknown flag, an unknown `--model` or a print-mode session selection that does not resolve
is a usage error: exit 2, a message on stderr and nothing on stdout. `--resume` is refused for the
same reason — the session picker cannot be drawn — so name the session with `--session` or
`--continue` instead.

A tool named explicitly in `tools.extra` (or `LUNATE_EXTRA_TOOLS` / `--extra-tools`) that cannot be
offered fails the startup rather than a run that silently lacks it: `semantic_search` without a
bindable `usages.embeddings` profile exits 2 with the profile's message on stderr (and, with
`--json`, in the stream), before any model request. The interactive session refuses the same startup:
it shows the message as an error notice, composes no session and exits 2 instead of running without
the tool.

A run can also be named before it starts: `--session-id <id>` creates `<id>.jsonl` in the working
directory's session directory when that file does not exist and continues it when it does. The id is
the run's session id, so `run_started` and `run_finished` carry it as `sessionId`, and the flag stays
on the process command line for a supervisor that looks a run up by it. An id outside the session id
grammar — 1 to 128 characters from `A-Z`, `a-z`, `0-9`, `.`, `_` and `-`, starting with a letter or
digit and without `..` — is a usage error (exit 2) naming the flag and the value, and `--session-id`
is mutually exclusive with `--session`, `--continue`, `--resume` and `--no-session`.

Print mode is also where a non-interactive run that was started another way ends up: a run with piped
stdin never prompts, and `TERM=dumb` without a terminal is print mode only
([terminal setup](terminal-setup.md)).

## Read the exit code

| Code | Meaning |
| --- | --- |
| 0 | the run finished with the `stop` reason |
| 1 | a run error, a `token_limit` stop, or a failure before a clean finish |
| 2 | a `length` or `step_limit` finish, every usage error, and a startup refusal (an explicitly enabled tool that cannot be offered) |
| 3 | a `cost_limit` finish |
| 4 | a `time_limit` finish |
| 130 | the run was cancelled |

## Approve tool calls without a person

Nobody can answer the approval panel in print mode, so the resolved `approval` policy maps onto tool
risk: `ask` (the default) allows read-only tools and denies file writes and commands, `auto-edit`
also allows file writes and edits and denies commands, and the per-run `--yolo` flag allows
everything. The interactive tracked-file refinement of the `ask` level is a TUI rule; print mode's
approximation is the mapping in the table. The web tools are not offered at all in a print run, so
no policy or flag decision about them arises here
([what a headless run is offered](#what-a-headless-run-is-offered)).

| Approval | Read-only tools | Writes and edits | Commands |
| --- | --- | --- | --- |
| `ask` (default) | allowed | denied | denied |
| `auto-edit` | allowed | allowed | denied |
| `--yolo` | allowed | allowed | allowed |

A denied call becomes an error tool result the model can read, the file or command is untouched, and
one diagnostic line on stderr names the tool and the policy. A call that changes trust or writes the
state root is never approved silently: a run with no panel declines it. `yolo` is not a setting —
only the per-run flag exists, and a settings file that carries it fails validation.

## What a headless run is offered

Print mode is its own prompt layer, not an interactive session with the lights off: a `-p` run is
offered exactly four tools — `read`, `write`, `edit` and `bash` — and nothing else. Every other
built-in tool is withheld: `ask_user` (nobody to answer), `todo` (nobody watching), `web_search`,
`web_fetch` and a source's own `web_…` tool (no one to grant an open-world call), `bash_output` and
`bash_kill` (the background job controls a single-turn run does not keep), `remember`, a configured
optional search tool (`grep`, `find`, `ls`, `semantic_search`), `generate_image`, the Roslyn `cs_*`
tools, and every extension- and MCP-provided tool. The set is an allowlist, so a tool that arrives
later is withheld until this list names it. A model that calls one anyway gets an ordinary
unknown-tool result that names the tools it does have, and the run carries on. `--tools` can narrow
the set further but cannot add a withheld tool back. The decision layer's `decide` is withheld the
same way even when `decisions.tool` is on: its profile still runs the approval and routing decisions
the mode configures, but the information tool is not one of the four and is never declared.

The prompt's unattended section is the `print` overlay, and it is off by default: set
`"printOverlay": true` in `~/.lunate/settings.json` ([settings](settings.md)) and a `-p` run
composes the section after the base prompt. The switch is user-settings only on purpose: a cloned
repository must not change the prompt the run composes, so a `printOverlay` row in the workspace's
`.lunate/settings.json` is ignored — the run says so on stderr and composes what you chose — and it
neither turns the layer on nor turns your own selection off. Without the row the `-p` composition
is the base prompt byte for byte, and the interactive session and ACP never compose the section.

The run's session records the layers it composed in order: a `layers` prompt-section entry reads
`base`, followed by `print` when the row turned the section on. The record names the selection the
run made — a resume recomposes from the binary and appends a new entry only when the row changed —
and a `--system-prompt` replacement, which owns the whole prompt, records no layer at all. The
entry is inspection, not instruction: no recorded layer text is replayed into a resumed prompt.

The section carries the workflow in four steps: reproduce the problem first by running the command
or the test that fails and reading its output; fix it with the smallest change that addresses what
was reproduced; verify with the targeted test that reproduces the issue, then with the tests
covering the files it changed, where the repository's full suite cannot run the targeted test is the
verification; and stop when the fix is verified — answer in a few lines and stop instead of
re-reading, re-running tests for confidence or polishing what already passes. The interactive
session composes its prompt without that section and offers the full set.

MCP form elicitation in a print run is cancelled immediately with the `unanswered: no user present`
outcome in the tool result; an unattended run that does offer `ask_user` returns the same result
instead of waiting. Nothing reads stdin and the stdout contract is unchanged.

## Cap the run's steps, cost and time

A run is capped by its step limit — 50 model calls by default — and can also be capped by cost and
wall-clock time. Set the step limit in `settings.json` with `maxSteps` (a positive integer) or per
invocation with `--max-steps <n>`; a value that is not a positive integer is a usage error (exit 2).
Raising it lets a long worker run pass 50 calls and still stop with `step_limit_reached` at the
configured ceiling. The 50-call default is usually enough for a scripted job but not for a worker
that edits, tests and commits over many files.

Print mode is usually unattended, so set a cost limit there as well: `lunate -p --max-cost 2 "…"` is
a budget the run cannot exceed without saying so. `--max-cost <usd>` and `--max-time <duration>` set
the run's cost and wall-clock limits for that invocation, overriding the corresponding settings;
`--max-time` accepts integer seconds or a `s`, `m`, `h` suffix. The limits themselves are on
[Run limits](usage.md#run-limits).

- A cost limit over a model the catalog cannot price refuses to start, because an unknown price is
  not `$0`; pass `--allow-unpriced` only when the limit may cover priced usage alone.
- Either cost or wall-clock limit ends the run when the reached value equals the limit, with a
  notice that names the limit, its value and the spend or time reached. The limit is recorded in the
  session.
- Print mode exits `3` for a cost limit and `4` for a time limit.

## Related

- [The JSON event stream](json-events.md) — one line per event, for scripts
- [Run Lunate inside an editor over ACP](acp.md) — the editor-driven mode
- [Scripted setup, trust and unattended runs](ci.md) — the CI story around print mode
- [Run limits](usage.md#run-limits) — the same budget inside a session
- [Models and providers](models-and-providers.md) — which models carry a price
- [Troubleshooting](troubleshooting.md) — what a refused print run means
