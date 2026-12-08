## Context

The doctor report already owns the composition the new facts need. `BashGuard` resolves the
mechanism a run wraps the shell with and carries the one-line notice the tool prints; the welcome
header and `/context` already report its `BashGuardStatus`. `HarnessFactory.CreateTools` decides the
built-in tool set from settings, `AskUserTool` is added by both frontends, and `OptionalTools` owns
the core and optional names. `LunateHome` resolves the state root and already has the
`LUNATE_HOME`/default spelling that `lunate --version` prints. None of these facts reach doctor's
report today.

```text
lunate doctor
    |
    v
DoctorCommand.Run(args, output, errors, seams)
    |
    +--> DoctorReport.Collect(seams)                       (unchanged facts)
    |      +--> DoctorFacts.HomePath   -> LunateHome.Store + LUNATE_HOME variable
    |      +--> DoctorFacts.GuardFact  -> BashGuard(GuardTarget, GuardProbe)
    |      |                              .Wrap(ShellResolver.Resolve(), cwd)
    |      |                              -> BashGuardStatus + GuardCommand.Notice
    |      +--> DoctorFacts.ResolveModel -> provider, model, credential
    |      |                              + provider entries and catalog (for the tool fact)
    |      +--> DoctorTools.Plan         -> OptionalTools.CoreNames + ask_user
    |                                     + offered usage-backed names
    |                                     + configured names the run cannot register
    |
    +--> DoctorView.WriteText / WriteJson                  (same record, new fields)
    +--> 0 healthy / 1 required path or settings problem / 2 usage
```

## Goals / Non-Goals

**Goals:**

- Report the guard state and the notice a run would print, so the "bubblewrap was not found … runs
  unconfined" line is in the bug report before anyone reads a log.
- Report the built-in tool names a `-p` run is actually offered on this machine: names the settings
  enable *and* this environment can register.
- Report the home the CLI bound and whether `LUNATE_HOME` supplied it.
- Keep doctor offline, secret-free and exit-code-stable.

**Non-Goals:**

- No MCP server, container engine or extension host is started to enumerate tools.
- No provider reachability probe and no model request; the resolved model stays a cached-catalog
  answer.
- No new command-line flag: doctor still accepts only `--json`.
- No public API change.

## Decisions

- **Resolve the guard; do not infer it from `PATH`.** The card is about what a run *has*, and the
  guard separates "installed" from "works" with its own probe. Doctor therefore builds a real
  `BashGuard` from `GuardTarget.Resolve()`, resolves the shell through `ShellResolver`, and calls
  `Wrap` once with the working directory. Alternative: check `bwrap` on `PATH`, rejected because it
  would report the eval container as guarded when the binary exists but cannot start — the exact
  incident this card is about.
- **Report the guard status plus the notice, as two facts.** Mechanism and probe state alone cannot
  carry the reason (`bubblewrap was not found`, `could not start`, AppArmor, already inside a
  sandbox). The notice comes from `GuardCommand.Notice` verbatim, so doctor and the run cannot
  word the same state differently. Alternative: a second wording in doctor, rejected because the
  notice is the string a maintainer greps for.
- **The guard probe is the one new external fact, and the offline requirement names it.** It runs a
  local mechanism (`bwrap`, `sandbox-exec`, `setpriv`) with `/bin/true`, no network and no engine.
  A settings file with `bashGuard: false` runs no probe at all, matching the session.
- **The tool list is built from the settings table and the usages' requirements, not by
  constructing tools.** Composing the real registry would build clients and register a web
  credential's strip list — a side effect doctor must not have. The list is therefore
  `OptionalTools.CoreNames` (which already mirrors `HarnessFactory.CreateTools`' registration
  order), `ask_user`, the valid `tools.extra` names, `generate_image` when `usages.image` resolves
  and its credential is available, and `decide` when `decisions.tool` is on and
  `decisions.profile` resolves; a test pins the core list to the factory so the table cannot drift.
  Alternative: start MCP servers to list their tools, rejected because doctor must not start
  anything.
- **A configured name is reported as offered only when the run would register it.** The factory
  registers `semantic_search` only when its embeddings binding resolves and the harness adds
  `decide` only when the decision profile resolved, so a settings-only list claims a tool a `-p`
  run never gets — the false positive #1115's review found. Doctor resolves each usage profile the
  way the run does (settings profile, provider entry, catalog model) and checks the usage's declared
  requirement (`EmbeddingsUsage.RequireEmbeddingsCapability`, `ImageGenerationUsage.RequireImageOutput`,
  `DecisionUsageModels.RequireDecisionCapability`). The embeddings and image bindings build their
  client eagerly, so their credential must resolve for the tool to register: doctor checks the same
  credential reference for availability, without returning or printing the value. The decision
  client defers its credential to first use, so its tool still registers without one. Doctor then
  reports a name it cannot register on a `tools not offered:` line with the reason. Alternative:
  call `EmbeddingsUsage.Resolve` and friends, rejected because it builds a provider client, and
  doctor builds no client. The tool fact still never decides health: a run whose
  `semantic_search` binding is missing refuses to start, and doctor reports that refusal as a fact
  with exit 0.
- **Extension and MCP tools are out of the report.** They exist only after the extension host or a
  server starts, which the offline contract forbids; the spec states it, so a partial list is not a
  silent one.
- **`home` is the state path plus its source.** The path is already reported as `state`; what a bug
  report cannot tell today is whether the run was pointed at a directory. `home` carries the path
  and `LUNATE_HOME` or null, using `LunateHome.IsConfigured`, so it agrees with `lunate --version`.
  Alternative: a bare boolean, rejected because the path belongs beside the answer.
- **Nothing new decides health.** The exit code still comes from the required paths and a readable
  settings file; an unavailable guard or an empty tool list is a reported value. Alternative: fail
  when the guard is unconfined, rejected because an unguarded run is the normal case on Windows and
  in a container, and doctor would then be unhealthy on every eval instance.

## Risks / Trade-offs

- [The guard probe may be slow or hang] -> `GuardProbe.RunMechanism` already caps the probe at 5
  seconds and reports the timeout as the probe failure; doctor reports that text.
- [A mechanism probe's output could be long] -> the probe collapses newlines and trims; the notice
  is one line like the run's own.
- [The tool table could drift from the factory] -> a unit test compares `DoctorTools`' core list
  with the names `HarnessFactory.CreateTools` registers for a bare workspace.
- [Doctor's usage check could accept a profile the run refuses] -> the check calls the same
  capability requirement and credential-reference resolution the run calls, resolves through the
  same `ModelSelectionResolver`, and distinguishes the eager embeddings/image clients from the
  deferred decision client; the only step it skips is building the client.
- [A settings file whose provider store or catalog does not read] -> every configured usage-backed
  name is reported not offered with the read error, and the health stays decided by the required
  paths.
- [A settings file that does not load has no `bashGuard` value] -> the guard uses the settings
  default (`true`) and the report already carries the load problem and exits 1.
- [Resolving the guard reads the process `LUNATE_HOME`, while the report's path may be a seam] ->
  production passes no seam so both agree; tests inject `BashGuardTarget` so no test moves the
  process environment.

## Migration Plan

No migration. Existing fields, their text labels and the exit codes are unchanged; new keys are
additive in the JSON object, so a consumer that reads the old fields keeps working.

## Open Questions

None.
