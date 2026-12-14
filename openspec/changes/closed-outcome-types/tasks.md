## 1. Session entry set

- [x] 1.1 Add the compile-only exhaustive match over every `SessionEntry` case and the reflection assertion that every direct subtype is sealed in `SessionFormatTests`, and keep the unknown-discriminator test.
- [x] 1.2 Mark `SessionEntry` `closed` and confirm the build reports no other derived type.

## 2. Tool-calling outcome

- [x] 2.1 Add the exhaustive, wildcard-free match test over `AgentToolCallingResult` in `AgentHookPointsTests` and keep the mutation and block tests.
- [x] 2.2 Mark `AgentToolCallingResult` `closed` and remove the wildcard from `AgentHarness.Tools.ApplyToolCallingAsync`, naming `Proceed` with and without mutated arguments.

## 3. Spill outcome

- [x] 3.1 Add the exclusive-outcome test (exhaustive match plus one field owner per case) in `ToolOutputSpillTests` and update its existing result assertions.
- [x] 3.2 Replace `ToolOutputSpillResult` with the `Spilled(path)`, `TooLarge`, `Failed(error)` union and match it in `AgentHarness.Tools.Spill` and the other test call sites.

## 4. Clipboard outcome

- [x] 4.1 Add the exclusive-outcome test (exhaustive match plus a field inventory per case) in `ClipboardImageTests` and move the resolver and test stubs to the case construction.
- [x] 4.2 Replace `ClipboardImageResult` with the five-case union, delete `ClipboardImageStatus`, and match every case in `ImageInputResolver.ReadClipboardAsync`.

## 5. Gate and close

- [x] 5.1 Run `dotnet csharpier format .`, build the touched projects and their test projects, and run the named test classes.
- [x] 5.2 Update `docs/dev/csharp-15.md` with the new examples.
- [x] 5.3 Write `changes/<pr>.md`, run `openspec validate --all --strict`, sync the delta specs and archive the change as the last commit.
