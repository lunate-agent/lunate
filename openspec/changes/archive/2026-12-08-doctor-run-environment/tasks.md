## 1. Report model and facts

- [x] 1.1 Add the doctor records for the bound home, the resolved guard (status plus notice) and the offered tool names, with the JSON and text views built from them.
- [x] 1.2 Add the home fact: the state path plus `LUNATE_HOME` when that variable supplied it, null for the default profile root.
- [x] 1.3 Add the guard fact: short-circuit `bashGuard: false` to `none`/`not run`/`disabled`, resolve the shell, wrap once through `BashGuard` with the working directory, and keep `GuardCommand.Notice` verbatim; seam the target, probe, shell and working directory.
- [x] 1.4 Add `DoctorTools` with the core list taken from `OptionalTools.CoreNames`, `ask_user` and the valid `tools.extra` names, and offer `generate_image`, `semantic_search` and `decide` only when the usage behind the name resolves through `ModelSelectionResolver` and its declared requirement, without building a client; the eager embeddings and image usages also require their credential reference to resolve, while the deferred decision usage still registers without one. A name it cannot register is reported as not offered with the reason.
- [x] 1.5 Extend `DoctorView`'s text lines and JSON object with `home`, `bash guard` plus its `notice`, `tools` and `toolsNotOffered`, formatted with `CultureInfo.InvariantCulture`.

## 2. Tests

- [x] 2.1 Test the text and JSON report carry the bound home, the guard state and the tool names for a healthy fixture.
- [x] 2.2 Test the "bubblewrap was not found … this command runs unconfined" notice end to end through a fake guard probe, and that the probe runs once.
- [x] 2.3 Test a disabled `bashGuard` reports `none`/`not run`/`disabled` with no probe call.
- [x] 2.4 Test an unavailable guard leaves the exit code 0 and adds no problem.
- [x] 2.5 Test `DoctorTools.Core` equals the names `HarnessFactory.CreateTools` registers for a bare workspace, and that a configured usage-backed name is offered only when its profile resolves.
- [x] 2.6 Test the JSON `home.variable` is `LUNATE_HOME` when the variable supplied the root and null for the default.
- [x] 2.7 Test a configured `semantic_search` without a resolvable embeddings binding is reported not offered in the text and JSON report, names the reason, and stays healthy at exit 0; and that a resolvable embeddings profile offers it.
- [x] 2.8 Test a bound `usages.image` and an enabled `decide` are reported not offered when their profile does not resolve, and offered when it does.
- [x] 2.9 Add regression cases with a resolvable embeddings profile and a resolvable image profile whose `env:` credential is unset, and assert the tool is reported not offered with the missing variable named; the positive embeddings case sets the credential.

## 3. Documentation and release note

- [x] 3.1 Name the guard state and notice, the print-path tool list and the bound home in `docs/cli.md` and `docs/troubleshooting.md`.
- [x] 3.2 Add `changes/<pull-request-number>.md` with the release-note line.

## 4. Verification

- [x] 4.1 Run CSharpier, the touched Release builds and `DoctorCommandTests`.
- [x] 4.2 Run `openspec validate doctor-run-environment --type change --strict`.
- [x] 4.3 Sync specs and archive with `openspec archive doctor-run-environment --yes` as the last commit.
