## 1. Tests first

- [ ] 1.1 `SystemPromptTests`: a print composition is the base with the `print` overlay appended
      after the `AGENTS.md` block; an interactive composition is exactly today's base; the budget
      holds for base plus overlay.
- [ ] 1.2 `SystemPromptParityTests`: interactive and ACP still send one identical message; print sends
      the base plus overlay, and its prompt names no withheld tool.
- [ ] 1.3 `PrintModeTests`: a print run declares none of `ask_user`, `todo`, `web_search`,
      `web_fetch`; a scripted call to `ask_user` is the unknown-tool result and the run still exits 0
      with only the answer on stdout; `--tools read,web_search` is a usage error naming it.
- [ ] 1.4 `PrintQuestionFallbackTests`: the print run offers no question tool, reads no stdin and
      proposes no question decision.
- [ ] 1.5 `NativeWebSearchPrintModeTests`: with `tools.nativeSearch` on and a declaring model, a print
      run declares neither the native search nor the local function.
- [ ] 1.6 `DoctorCommandTests`: the print-path tool table matches the print composition and carries
      none of the four withheld names.
- [ ] 1.7 An MCP/extension tool named `web_lookup` is withheld from a print run and offered to an
      interactive session.

## 2. The mode layer

- [ ] 2.1 Add `src/Lunate.Coding/overlays/print.md` and embed it in `Lunate.Coding.csproj`.
- [ ] 2.2 Add `PrintOverlay` (section text, withheld names, `Withholds`) and `PromptMode`.
- [ ] 2.3 Add the internal mode-aware `SystemPrompt.Compose` overload; interactive and ACP pass the
      interactive mode, print passes print.

## 3. The narrowed tool set

- [ ] 3.1 Give `HarnessFactory.CreateTools` and `CreateWorkspaceTools` an optional withholding
      predicate, applied to the core, optional, image and decision-backed registrations.
- [ ] 3.2 `PrintMode`: do not register `AskUserTool`; filter extension and MCP tools and the inherited
      list with the predicate; pass it to the workspace factory.
- [ ] 3.3 `DoctorTools`: build the print-path list without the withheld names and without
      `ask_user`.

## 4. Docs and gates

- [ ] 4.1 `docs/print.md`: what a headless run is offered and where it stops.
- [ ] 4.2 `docs/usage.md`: the prompt's mode layer.
- [ ] 4.3 Run the touched test classes, `openspec validate print-mode-overlay --strict`,
      `dotnet csharpier check .` and the fast gate.
- [ ] 4.4 Add `changes/<pr>.md`, then archive the change as the last commit.
