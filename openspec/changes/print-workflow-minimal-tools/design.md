## Context

The `-p` mode overlay from #1110 (ADR-0048's mode layer) does two things: it states where a headless
run stops, and it withholds the tools a run with nobody in it cannot use — a denylist of the person
tools and web calls. The #1044 frontier comparison measured what is missing: the SWE-bench task
template's four steps (reproduce, fix, verify, stop when verified) over a minimal tool set resolved
16 of 24 instances at 479 steps against the unframed arm's 15 of 24 at 784; the same template over
the full tool set was worse than both (598 steps, 36 min). Lunate has no harness template — the
`print` overlay is the product's version of it — so the workflow and the tool limit belong there.

Two seams already exist and do not move: the section is an embedded resource composed last
(ADR-0048 decision 1), and `HarnessFactory.CreateTools`/`CreateWorkspaceTools` take one withholding
predicate that `PrintMode` also applies to MCP tools, extension tools, inherited tools and the child
workspace factory. This change changes the text and turns the predicate around.

```text
  print.md ── embedded resource ──┐
                                  ├──► SystemPrompt.Compose (base, class, print) ──► system message
  printOverlay row (user only) ───┘

  PrintOverlay.OfferedToolNames = [read, write, edit, bash]
        │
        ├──► CreateTools(withheld:) ──► core / optional / image tools removed
        ├──► CreateWorkspaceTools(withheld:) ──► child registry, extension + inherited tools removed
        ├──► PrintMode ──► MCP and extension tools filtered; inherited list filtered
        └──► DoctorTools.Core and Plan ──► the print-path list a bug report reads
```

## Goals / Non-Goals

**Goals.** The `print` section carries the four steps, in that order, in the product's own words. A
`-p` run offers exactly `read`, `write`, `edit` and `bash`, whatever source would contribute another
tool. `doctor` reports the same four. The gate's arms are committed and its report carries what the
gate asks for — resolved, gained and lost, per-phase steps and token lanes beside the unframed arm,
with `1044-frontier-framed` named as the reference line — so the verdict of ADR-0048 decision 6 is
read from one `--arm lunate` run.

**Non-goals.** The class overlays and the family tweak (their own cards). Every measurement result:
this change commits the run definition, it does not observe it (the session has no container runtime
that can hold the official instance images, and the four-arm run is hours on the eval host). A new
tool table for the interactive modes — they keep the full set, including `decide`.

## Decisions

### D1 — The allowlist is the table, not another denylist

`PrintOverlay.OfferedToolNames` is the four work tools in registration order, and
`PrintOverlay.Withholds(name)` is `!OfferedToolNames.Contains(name)`. A denylist cannot promise
"exactly four": a new built-in, a Roslyn tool, or an extension or MCP server that arrives later
would be offered by not being named. The allowlist makes the closed set the default and the
withholding needs no source-specific knowledge.

The table is read at every existing seam, unchanged: the composed core registry (which removes the
optional search tools, the image tool, the bash job controls, memory and the web tools), the
extension and inherited lists, the child workspace factory, and `doctor`. `decide` is outside the
table too: `AgentHarness` would add it after composition when the decision profile resolves, so the
print harness sets `DecideTool` off; a configured profile still gates approvals and route selection.

### D2 — The workflow is four numbered steps, after the unattended framing

`print.md` keeps the paragraph that explains the run is unattended (no question, no reader, no web
access; decide and state one assumption) and then says "Work in four steps, in this order": reproduce
first by running the failing command or test and reading its output; fix with the smallest change
that addresses what was reproduced; verify with the targeted test and then the tests over the changed
files, where the full suite cannot run the targeted test is the verification; stop when verified and
answer in a few lines, without re-reading, re-running for confidence or polishing. The order is the
point: #1044's unframed arm kept editing after the fix, and the template's cut of explore and
after-fix steps is what the reference line measures.

Base plus overlay is about 370 tokens by the repository's estimator, well under the 1,000-token
budget ADR-0048 decision 7 sets for Lunate's own text, and under the 750-token headroom the test pins.

### D3 — The row still selects only the text

The switch is unchanged: `printOverlay` merges off, is user-scope only, and a project row is ignored
with one warning (#1110's decision). The tool set applies with or without the row, because the card
asks for the set the mode offers and the `print-mode` spec already says the withholding needs no
setting. `--tools` still narrows the four and still refuses a name outside them.

### D4 — `doctor` reports the four and explains what it withholds

`DoctorTools.Core` is the four core names the mode offers. `Plan` no longer offers a configured
`tools.extra`, `generate_image` or a resolved `semantic_search`: the mode withholds them from the
model, so reporting them as offered would be a lie a bug report carries. Each configured name is
reported under `tools not offered:` with the mode's reason; a `semantic_search` whose embeddings
binding does not resolve keeps the run's own startup-refusal reason, because the run fails before
the mode withholds it. A configured `decide` is reported not offered with the mode's reason whether
or not its profile resolves, because the mode never declares it.

### D5 — The gate is committed as data, its result is not claimed

`eval/swebench/print-overlay.json` names four arms: overlay on and off on `gpt-6-luna` and on the
budget model, over the 27 instances the #1044 comparison ran, under one cost cap. An arm enables the
row through its prepared home — a `settings.json` with `printOverlay: true`, the same mechanism the
semantic-search arms use for `tools.extra` — and the summary and the rendered markdown carry the
overlay state beside framing and tools, so the paired result cannot be read without it. The on and
off arms differ in exactly that row. The reference line is `1044-frontier-framed`, not the base: the
card asks for at least 3 more resolved with no more than 1 lost against the unframed arm.

No result is recorded here: running it needs live provider credentials and the official SWE-bench
container images, and this session has no container runtime that can hold them. The pull request
reports that acceptance check as not met and says what it needs.

### D6 — The report carries the gate, per phase

ADR-0048 decision 6 asks a paired question — at least three more resolved, no more than one lost —
and the card asks where the steps went, so the summary reports both instead of leaving them to be
derived by hand from `summary.json`. Two additions, both read from the run's own artefacts:

- **`swebench_phases`** splits an arm's steps into `explore`, `edit`, `verify` and `after-fix`. A step
  is one model call, and the phase comes from the tool calls that step issued — `edit`/`write` make
  it `edit`, a test command after the run's first edit makes it `verify`, a test command before that
  edit is the reproduction and stays `explore` — with everything else following the run's progress.
  The four counts are a partition, so they add up to `steps`, and each step's token lanes travel
  with it. It needs no container and no model: a trajectory is enough, which is why it is testable
  here.
- **The gate** pairs an on arm with the off arm of the same model and tier, compares only the
  instances both ran, lists what the on arm gained and lost, and passes the pair only on three
  gains and at most one loss. A short or failed arm leaves its pair `incomplete`, never passed.

The definition may name the `reference` line (name, resolved, attempts, steps, phase steps), and the
report prints it in the gate section: the card is explicit that the overlay is gated against the
unframed arm while `1044-frontier-framed` is the reference it reproduces, and a report that named
only the two arms would read as if the off arm were the base.

The result still belongs to a run: this change records what the report must carry, and the pull
request reports the measurement as not met.

## Risks / Trade-offs

- **The mode loses extension and MCP tools entirely.** That is the card's limit, and the reason the
  template-with-all-tools arm was worse: a `-p` run cannot reach a server's tool even with `--yolo`.
  The extension host and MCP servers still compose and start, so their prompts, trust checks, notices
  and lifecycle commands are unchanged; only their tools are not declared.
- **A user who configured `grep` for a print run loses it.** Documented in `docs/print.md`; the
  configured name is reported by `doctor` instead of silently disappearing.
- **The four-step text can be wrong for a repository whose tests do not reproduce.** Step 3 says the
  targeted test is the verification where the full suite cannot run, so the model still has a rule.
- **The gate can fail.** If the paired run resolves fewer than 3 more with more than 1 lost, the
  overlay does not ship per ADR-0048 decision 6 and the card is reworked; the arms are committed so
  that verdict is one command, and the reference numbers are named in the definition's notes.

## Migration

No session-format, public-API or approval change. A script that read a `tool_call_result` for an MCP,
extension, `grep`, `todo` or web tool from `lunate -p --json` now sees the unknown-tool result
instead; `docs/print.md`, `docs/ci.md` and `docs/how-lunate-works.md` say so. Interactive and ACP
runs compose the same prompt and offer the same tools as before.

## Open Questions

None. The one decision with a maintainer dimension — the ADR-0048 ship gate — is the card's own
acceptance check, reported in the pull request rather than decided here.
