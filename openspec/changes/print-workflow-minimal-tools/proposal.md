## Why

A `-p` run still works like an interactive turn with the lights off: the prompt says where the run
stops but not how to get there, and the model is offered nine built-in tools plus whatever extensions
and MCP servers contribute. The #1044 frontier comparison measured what the process is worth — the
task template's four steps (reproduce, fix, verify, stop when verified) over the minimal tool set
resolved 16 of 24 instances at 479 steps against the unframed arm's 15 of 24 at 784, with the same
template over the full tool set worse than both (598 steps, 36 min) — so the workflow and the tool
limit belong together, in the product's own `-p` overlay rather than in a harness template. Lunate has
no harness template: the `print` overlay is the product's version of it (ADR-0048's mode layer), and
it is where this text and this tool set live.

## What Changes

- **The `print` overlay carries the workflow in four steps.** The section a `-p` run composes when the
  `printOverlay` settings row selects it says: reproduce the problem first, then fix it, then verify
  it with the test that reproduced it, then stop when it is verified — the template's four steps in
  the product's own words, beside the unattended framing the section already carries.
- **A `-p` run offers exactly `read`, `write`, `edit` and `bash`.** The mode's tool set becomes an
  allowlist instead of a denylist: the composed registry, the extension tools, the MCP tools, the
  inherited tools and the child workspace factory keep only those four, so `ask_user`, `todo`, the web
  tools, `bash_output`, `bash_kill`, `remember`, the optional search tools, `generate_image`, the
  Roslyn tools and every MCP tool are not declared and not callable. `--tools` still only narrows what
  the mode offers. The decision layer's `decide` is withheld the same way: a configured decision
  profile still runs approvals and routing, but the information-only tool is outside the four and the
  harness is not asked to add it, so `decisions.tool` has no effect in `-p`.
- **The switch is unchanged.** The section still merges **off by default**, selected only by the
  `printOverlay` row in the **user** settings file; a project row is ignored with one warning
  (#1110's decision). The withheld tool set is the mode's own and needs no row.
- **`doctor` names the four.** Its print-path tool list follows the same table, so it reports the four
  core names, still reports a configured `semantic_search` the run cannot register, and no longer
  claims a configured `tools.extra` name or `generate_image` that the mode withholds.
- **The measurement is committed as a run definition and its report.** ADR-0048's ship gate needs the
  paired SWE-bench comparison in `-p` — overlay on against overlay off, per phase — on `gpt-6-luna`
  and the budget model, with live provider credentials and the official container images. This
  change commits `eval/swebench/print-overlay.json` and the arm support that writes the `printOverlay`
  row into an arm's prepared home, so the gate is one `--arm lunate` run on the eval host. The
  summary's report carries what the gate is read on: each arm's token lanes and its steps split into
  `explore`, `edit`, `verify` and `after-fix` with each phase's tokens; the paired verdict of gains
  and losses against the unframed arm; and the `reference` line named in the definition
  (`1044-frontier-framed`, 16 of 24 at 479 steps), because the overlay is gated against the unframed
  arm while that line is the reference it reproduces. It does **not** observe the gate: the session
  that wrote this change has no container runtime that can hold the official instance images (the
  host's only one is a shared podman machine with 41 GiB free against 27 images of 1-2 GB each), and
  a 27-instance, four-arm run under a $7.50 cap is a run of hours on the eval box, so no resolved
  count, step or token figure is recorded, and the pull request reports the card's fourth acceptance
  check as **not met**, naming what the run needs and what was built instead. The result is not a
  maintainer step of this card; the card lists none.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `print-mode`: the `print` overlay section carries the four-step workflow (reproduce, fix, verify,
  stop when verified), and the mode offers exactly `read`, `write`, `edit` and `bash` — every other
  tool is withheld whatever source contributes it.
- `agent-loop`: the mode-overlay scenario states the workflow the `print` section carries, as part of
  what the section says about the run.
- `doctor`: the tools a print run is offered are the four core names, and a configured optional,
  usage-backed or `decide` tool the mode withholds is not reported as offered.
- `decision-layer`: the information-only `decide` tool is offered only when the mode offers it; a
  print run never declares it, even with a resolved profile and `decisions.tool` on.
- `benchmark-harness`: a run definition's Lunate arm may carry the print overlay's `printOverlay` row
  as data, the summary records it beside framing and tools, and the summary reports each arm's
  per-phase steps and token lanes and the paired gate verdict beside the definition's `reference`
  line, so the gate's arms are reproducible and its result is read from the report.

## Impact

- `src/Lunate.Coding/SystemPrompt/print.md` — the four steps.
- `src/Lunate.Coding/SystemPrompt/PrintOverlay.cs` — the allowlist behind `Withholds`.
- `src/Lunate.Coding/Commands/DoctorTools.cs` — the print-path list and the plan.
- Tests: `PrintOverlayTests`, `PrintModeTests`, `PrintDecisionGateTests`,
  `SystemPromptTests`/`SystemPromptParityTests`, `DoctorCommandTests`,
  `DoctorToolOfferTests`, `OptionalToolRegistrationTests`.
- Docs: `docs/print.md`, `docs/how-lunate-works.md`, `docs/ci.md`, `docs/security.md`.
- Eval: `eval/swebench/print-overlay.json` and its runner support (`swebench_phases.py`, the arm
  summary, the gate and the rendered report), the arm definition that produces ADR-0048's gate
  measurement and the report its result is read from.
- No public API change, no new NuGet package, no session-format change, no approval-tier change.

## Intent decisions

The grill-me interview answered on the card, the specs and the code (nobody else was available):

1. **Does the workflow compose always, or only with the row?** Only in the `print` overlay, which is
   off by default per the card's third acceptance line; a `-p` run without the row keeps the base
   byte for byte. The card puts the workflow in the overlay, and the overlay is the row's.
2. **Does the tool limit depend on the row?** No. The `print-mode` spec says the withholding needs no
   setting, and the card's second acceptance line asks for the set, not for a setting around it.
3. **Allowlist or denylist?** Allowlist: "exactly `read`, `write`, `edit`, `bash`" is a closed set,
   and a denylist cannot promise that a future tool or an MCP server stays out.
4. **What happens to `decide`?** It is withheld. The card's second acceptance line gives no exception
   and asks for exactly four tools, so `decide` — an information tool the harness would otherwise
   add — is outside the set; the decision layer's approvals and routing still run. This change
   amends `decision-layer`'s requirement to say a print run never declares it. The reviewer's first
   rework requested exactly this, and a composition test with a resolved profile now pins it.
5. **Does `--tools` still work?** Yes, as a narrowing only: a name outside the four is the usual
   usage error naming the tools the mode offers.
6. **Does the tool set change the startup refusal for a configured optional tool?** No. The run still
   resolves `semantic_search`'s usage and refuses to start without a bindable embeddings profile,
   exactly as the print-mode spec requires; the tool is then withheld from the model like the rest.
7. **Is the measurement in this change?** The report it is read on is: this change commits the arms
   and the summary's per-phase steps and tokens, the paired gains and losses, and the named
   reference line, so the gate's verdict is one `--arm lunate` run and no one derives it by hand. No
   result is recorded that this session cannot observe — it has no runtime that can hold the
   official instance images, and the four-arm 27-instance run does not fit in a session — so the
   pull request says so plainly as the one acceptance check not met. It is not passed off as a
   maintainer step, because the card names none.
8. **Why is the tool limit not behind the row?** The card's second acceptance line asks for the set a
   `-p` run offers, not for a setting around it, and the `print-mode` spec already says the
   withholding needs no setting. The row selects the section only; a run without the row still gets
   the four tools.
9. **Does the doctor report drop a withheld configured tool, or list it as not offered?** It lists it
   under `tools not offered:` with the mode's reason. A configured tool that the run silently lacks
   is exactly what that line exists for, and a resolved `semantic_search` whose embeddings binding
   is missing keeps the run's own startup-refusal reason rather than the mode's.
10. **Do the extension- and MCP-tool print tests disappear?** Their premise — a print run calling an
    extension or MCP tool — no longer exists, so they are rewritten to prove the opposite: the server
    or extension still composes and starts, and its tool is absent from the declarations and answers
    with the teaching unknown-tool result. The extension tool's execution path and MCP approval stay
    covered by the interactive session's end-to-end tests.
