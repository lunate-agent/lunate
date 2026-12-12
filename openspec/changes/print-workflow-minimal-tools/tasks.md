# Tasks — print-workflow-minimal-tools

The ADR-0048 ship gate is the card's fourth acceptance check, not a task of this change: it needs
live provider credentials, the official SWE-bench container images and a run of hours on the eval
host, none of which this session has. The arms that produce it and the report its result is read on
are committed (D5, D6); the pull request reports the check as not met and names what it needs.

## 1. Tests first

- [x] 1.1 `PrintOverlayTests`: the table is exactly `read`, `write`, `edit` and `bash`; every real
      tool a source contributes today (`ask_user`, `todo`, `web_search`, `web_fetch`, `web_lookup`,
      `bash_output`, `bash_kill`, `remember`, `grep`, `find`, `ls`, `semantic_search`,
      `generate_image`, `cs_outline`, `mcp__docs__search`) is withheld; the section states the four
      steps in order.
- [x] 1.2 `PrintOverlayTests`: a source tool outside the four is withheld from a print composition
      and offered to an interactive one (both a `web_` name and an ordinary one).
- [x] 1.3 `PrintModeTests`: a print run's first request declares exactly the four tools while `grep`
      and `ls` are configured, every withheld name is absent, the prompt names the four and carries
      the four steps.
- [x] 1.6 `PrintDecisionGateTests`: a resolved decision profile with `decisions.tool` on still
      declares exactly the four, and the prompt does not name `decide`.
- [x] 1.4 `DoctorCommandTests`: the doctor tool list is the four; a configured `grep` and
      `generate_image` are reported under `tools not offered:` with the mode's reason, in text and
      JSON.
- [x] 1.5 The extension, MCP, optional-tool and ui-showcase print tests are reworked to the new
      premise: the server or extension still composes and starts, its tool is withheld, and a call
      is the teaching unknown-tool result.

## 2. The section

- [x] 2.1 `src/Lunate.Coding/SystemPrompt/print.md`: the unattended framing and the four numbered
      steps — reproduce, fix, verify, stop when verified.
- [x] 2.2 The base plus the section stays under the 750-token headroom test (about 370 tokens by the
      repository's estimator).

## 3. The allowlist

- [x] 3.1 `PrintOverlay.OfferedToolNames` and `Withholds` as the closed set.
- [x] 3.2 No other seam changes: `CreateTools`, `CreateWorkspaceTools`, the MCP/extension/inherited
      filters and the child factory already read the one predicate.
- [x] 3.3 `DoctorTools.Core` is the four, and `Plan` reports every configured name the mode
      withholds as not offered with the mode's reason, keeping the run's own reason for a
      `semantic_search` whose embeddings binding does not resolve. A configured `decide` is
      reported not offered too, whether or not its profile resolves.

## 4. The gate's arms

- [x] 4.1 `swebench_run_support`: the `printOverlay` arm field, its validation (boolean, Lunate only,
      mini-swe-agent has no such row), `arm_print_overlay`, `print_overlay_home_files`, and
      `printOverlay` in the per-instance row and the arm summary.
- [x] 4.2 `swebench_run`: an overlay arm's prepared home is the row (or an existing prepared home
      plus the row), and the rendered markdown names the overlay beside framing and tools.
- [x] 4.3 `eval/swebench/print-overlay.json`: four arms — on and off on `gpt-6-luna` and on the
      budget model — over the #1044 27-instance sample under one $7.50 cap with the opencode-go
      quota endpoint, and a committed-definition test pinning the pairing, the sample and the
      allowance.
- [x] 4.4 `swebench_phases`: the four phases read from a trajectory's own event stream (a step is
      one model call, `edit`/`write` make it `edit`, a test after the first edit is `verify`, a test
      before it is the reproduction and stays `explore`), with the four counts summing to `steps`
      and each step's token lanes travelling with its phase. Tests: `test_swebench_phases.py`.
- [x] 4.5 The summary and the rendered report carry the token lanes and the phase split per arm and
      per phase, the paired gate (gains, losses, verdict against ADR-0048 decision 6, `incomplete`
      for a short arm) and the definition's `reference` line, with `1044-frontier-framed` named in
      `print-overlay.json` and printed in the gate section. Tests: `test_swebench_phases.py`,
      `SwebenchPrintOverlayDefinitionTests`.

## 5. Docs

- [x] 5.1 `docs/print.md`: the four tools, the withheld list including `decide`, and the four-step
      workflow; `docs/settings.md` and `docs/decisions.md` say `decisions.tool` has no effect in `-p`.
      The settings row is a `scripts/docs-sync` region, so the sentence lives in the
      `decisions.tool` description in `src/Lunate.Coding/settings-schema.json`; the generated page
      carries it and stays in step with the schema.
- [x] 5.2 `docs/how-lunate-works.md`, `docs/ci.md`, `docs/security.md`: the four tools and the
      four-step section.
- [x] 5.3 `scripts/docs-check --check`.

## 6. Gates and archive

- [x] 6.1 `dotnet csharpier check .`, `openspec validate --all --strict`, the Release build of the
      touched project and test project, and the touched test classes.
- [x] 6.2 `changes/<pr>.md` under the release's own headings.
- [x] 6.3 `openspec archive print-workflow-minimal-tools --yes` as the last commit.
