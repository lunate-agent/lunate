## Why

`lunate doctor` today reports the user's setup — paths, provider, credential presence, engines,
terminal — but not what a tool-backed run in the same environment actually has. The last eval
incidents were diagnosed from a log line the run printed at start (the bash guard's
"bubblewrap was not found … this command runs unconfined" notice), and a bug report cannot
reconstruct it from doctor's current facts; #383's deferred bash-guard requirements point the same
way. One offline command should name the guard state, the tool list a `-p` run is offered and the
home the CLI bound.

## What Changes

- `lunate doctor` gains three facts, in the text report and the `--json` object:
  - `bash guard`: the state the run's own guard resolves here — enabled or disabled by settings, the
    mechanism (`sandbox-exec`, `bwrap`, `landlock`, `none`), the probe result, and the one-line
    notice a run would print (the "runs unconfined" / "already inside a sandbox" text). The guard is
    resolved the way a session resolves it, with its single local mechanism probe.
  - `tools`: the names the built-in print path is actually offered here — the core registry set,
    `ask_user`, the enabled `tools.extra` names, `generate_image` when `usages.image` resolves and
    its credential is available, and `decide` when `decisions.tool` is on and
    `decisions.profile` resolves — plus, separately, every configured name this environment cannot
    register (`semantic_search` without a resolved embeddings binding or without its usage
    credential) with the reason, so the report never claims a tool a `-p` run would not get.
    Extension- and MCP-provided tools need their host and servers started, so they are not part of
    the report.
  - `home`: the state root the CLI bound and whether `LUNATE_HOME` supplied it or it is the default
    profile root, spelled like `lunate --version` and the welcome header spell it.
- The offline requirement is restated: doctor still makes no network request, starts no engine, MCP
  server or extension host, and prints no credential; the guard's one mechanism probe is added to
  the external facts it may read, and a usage whose client builds eagerly contributes its
  credential's availability without building the client or reporting the value.
- The new facts are reported, not judged: a disabled or unavailable guard, an empty tool list or a
  default home never change the exit code, which the state root and `settings.json` still decide.
- `docs/cli.md` and `docs/troubleshooting.md` name the new facts.

No public type changes: the report record, its view and the facts stay internal to `Lunate.Coding`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `doctor`: the report carries the resolved bash-guard state with its notice, the built-in print-path
  tool names it can actually register plus the configured names it cannot, and the bound home with
  its variable; the offline requirement names the guard probe and the usage resolution, including
  the eager clients' credential availability, without building a client as allowed local facts; the
  exit-code requirement states that these new facts never change it; the JSON requirement adds
  `bashGuard`, `tools`, `toolsNotOffered` and `home`.

## Impact

- `src/Lunate.Coding/Commands/DoctorReport.cs`, `DoctorFacts.cs`, `DoctorTools.cs`, `DoctorView.cs`,
  `DoctorCommand.cs` (the usage/docs sentence) and the test classes `DoctorCommandTests` and
  `DoctorToolOfferTests`.
- Reuses `BashGuard`, `GuardTarget`, `GuardProbe`, `ShellResolver`, `BashGuardStatus`,
  `OptionalTools`, `AgentSettings`, `ModelSelectionResolver` and the three usage requirement
  checks; adds no package and no public API.
- Docs: `docs/cli.md`, `docs/troubleshooting.md`.
