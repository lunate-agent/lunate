# Quickstart

This page answers how to go from a fresh install to your first task. The short answer: install one
binary, run `lunate` in a repository, confirm the setup wizard, and type a task.

## Install

The current stable release is on [GitHub Releases](../README.md#get-started). The default is a
self-contained install — the script for your platform below, Homebrew, Scoop or winget — which
carries its own .NET runtime, so nothing else is needed. Install it with the script for your
platform:

<!-- run: no installs a release from the network -->
```bash
# macOS (arm64) and Linux (x64)
curl -fsSL https://raw.githubusercontent.com/lunate-agent/lunate/main/install.sh | sh
```

```powershell
# Windows (x64)
irm https://raw.githubusercontent.com/lunate-agent/lunate/main/install.ps1 -OutFile install.ps1
./install.ps1
```

Homebrew (`brew tap lunate-agent/tap`, `brew install lunate`), Scoop and winget install the same
self-contained binary through their package manager, and winget serves it once its manifest is
accepted. The [distribution runbook](dev/distribution.md) owns the release assets and channel
operations.

## Install as a .NET tool

`dotnet tool install --global lunate` installs the same command as a **framework-dependent** .NET
tool: the package carries no runtime, so the machine needs the **.NET 11 runtime** (or SDK) to start
it. Prefer a self-contained route above unless .NET 11 is already installed.

```bash
dotnet --list-runtimes                     # needs a Microsoft.NETCore.App 11.x line
dotnet tool install --global lunate
lunate --version
```

Without that runtime the install still succeeds and the command fails to start:

```text
You must install or update .NET to run this application.
App: /Users/<you>/.dotnet/tools/lunate
Framework: 'Microsoft.NETCore.App', version '11.0.0' (arm64)
```

`lunate doctor` is the same framework-dependent binary, so it cannot run either and cannot report
the cause. Check `dotnet --list-runtimes` from the shell, then either install the
[.NET 11 runtime](https://dotnet.microsoft.com/download/dotnet/11.0) and re-run `lunate`, or switch
to a self-contained install: `dotnet tool uninstall --global lunate`, then the install script,
Homebrew, Scoop or winget above.

## Start in a repository

Lunate's first run is the setup wizard. It has two depths on one walk: **Quick** (the default) asks
provider, credential, connection test, model, model check and chat profile; **Detailed** asks every
setting as well — a custom provider's fields, thinking level, fast/decision profiles and the
decisions layer. Either depth can collect several providers in one run, each with its own
credential, connection test, model, model check and chat profile, before the fast/decision
profiles, the decisions layer and the summary. Nothing is written until the summary is confirmed.
Re-run it at any time with `/setup` in a session or `lunate setup` from a shell.

![The setup wizard walking provider, credential, connection test, model check and summary](media/setup-wizard.gif)

Start `lunate` in a repository with no usable configuration. When stdin and stdout are terminals,
the wizard opens instead of the prompt:

- **Mode** — the first step defaults to Quick; choose the mode row to switch to Detailed. Switching
  keeps every answer already collected. `/setup`'s scoped entries stay detailed.
- **Provider** — the twelve presets in [`providers.json`](../src/Lunate.Ai/providers.json) order,
  plus a custom OpenAI-compatible endpoint. Quick asks a custom provider's id and endpoint only;
  Detailed also asks its API family, credential placement, region and models URL.
- **Credential** — type a key (masked, stored only in `auth.json`), name an `env:`/`auth:`
  reference, or skip. A provider environment variable always wins over a stored key.
- **Connection test** — one discovery request to the provider's models URL; skippable.
- **Model** — search the discovered list or enter an id manually. The id is resolved against the
  catalogue in the provider entry's scope, so a custom endpoint's bare id — the wire form it
  serves — is staged as listed; only an id that several unrelated providers serve is asked about,
  by qualified id.
- **Model check** — one minimal completion that verifies the resolved family; it costs one short
  request, and `--no-model-check`, `--no-test` or the skip row avoids it.
- **Chat profile and thinking** — the name the session uses; Detailed also asks the reasoning level
  the model declares.
- **Fast and decision profiles** — Detailed only; both default to skip. Each offers a flat
  `provider/model` list across the provider configured in this run, every provider already
  configured on the machine, and any provider added inline with **Set up another provider inline…**
  (which runs the provider, credential, connection-test and model steps without leaving the usage
  step). The model check runs after the selection, states its cost first, and a skip stays marked
  unverified. A `systemone` model is labelled native Jev, any other adapter model is labelled
  adapter. The decision profile is written as the `decisions` profile, so a chat profile with that
  name skips the decision step instead of being replaced by it.
- **Another provider** — after a provider's steps, the provider list returns with **Add another
  provider…** and **Done**. Adding walks the provider, credential, test, model and profile steps
  again; **Done** continues to the decisions layer. Each provider keeps its own credential, and a
  later one may reuse an `env:`/`auth:` reference instead of storing a second key. A name already
  collected asks for a different name, so the first entry is never overwritten.
- **Decisions** — Detailed only; each switch is shown with the value it holds now and one explanatory
  line; the list stays open after each change and refreshes every row, and **Done — leave the
  decisions settings** leaves it.
- **Summary** — a manifest grouped by the file it will write (`providers.json`, `auth.json`,
  `settings.json`), one fact per line, with the connection/model-check results and a **Left at
  default / unchanged** block naming what the walk skipped and the command that changes it later
  (`/setup`, `/settings`, `lunate auth login`). A Quick walk's block names every setting Quick did
  not ask, the default it left, and that command. After the write, a short receipt names each
  touched file, the change-later commands and returns to the session. Both surfaces stay readable
  at 40 columns and never print a secret.

Quick never hides a default: a setting it skips appears in that block. `Esc` at any prompt ends the
run with nothing written. The full walk is the only path that writes several stores; the entry menu
below writes only the answers it collects.

## Give it a task

`/help` lists the built-in commands, `/model` switches the model, `Esc` interrupts the running turn
and `/quit` leaves. For a script or CI, [`lunate -p "summarise what changed on this branch"`](print.md)
prints one prompt's final answer and `--json` emits every event as one JSON line.

## Re-run the wizard from a session

On a configured install, `/setup` opens the entry menu instead of the full walk:

- add a provider,
- add a profile,
- change the chat profile,
- edit the decisions layer,
- walk everything.

Each entry is prefilled with the current values and writes only what changed, through the same
store writers as the full walk. `/setup` refuses while a turn is running. `/auth` remains the
shorter path for a missing credential.

## Scripted setup

`lunate setup` runs the same walk without a TTY. [CI and unattended runs](ci.md) owns the flags, the
provider requests each one sends and the trust decision a pipeline records.

## If the first run refuses

[Troubleshooting](troubleshooting.md#the-first-run-refuses) names each message, its cause and the
fix, including the print-mode error that exits 1.

## Related

- [Documentation home](index.md) — every task group and the page that owns it
- [Models and providers](models-and-providers.md) — `lunate auth`, custom endpoints, profiles and
  the model catalog
- [Let a second model help decide](decisions.md) — the optional decisions layer
- [Use the terminal](usage.md) — the interactive session after the first run
- [Scripted setup, trust and unattended runs](ci.md) — the same walk without a TTY
- [Configuration](configuration.md) — where files live and the project scope
- [Settings reference](settings.md) — every settings key, generated from the schema
