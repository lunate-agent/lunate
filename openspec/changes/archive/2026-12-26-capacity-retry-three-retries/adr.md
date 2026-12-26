# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change. This change corrects the capacity retry threshold in CI
workflow policy to match the 2026-12-25 maintainer Decision; it introduces no durable architectural
decision.

## In-Force ADRs Reviewed

- `adr/0001-no-aot-single-file-budgets.md`
- `adr/0002-layering-and-meai-model-types.md`
- `adr/0003-loop-own-vs-maf-harness.md`
- `adr/0004-mintty-input-support.md`
- `adr/0005-addendum-paired-order-verdict.md`
- `adr/0005-addendum-relative-startup-gate.md`
- `adr/0005-addendum-startup-floor.md`
- `adr/0005-budget-calibration.md`
- `adr/0006-roslyn-placement.md`
- `adr/0007-live-area-concurrency.md`
- `adr/0008-release-publish-flags.md`
- `adr/0009-memory-budgets.md`
- `adr/0010-addendum-prompt-caching.md`
- `adr/0010-anthropic-adapter.md`
- `adr/0011-repo-quality-tooling.md`
- `adr/0012-addendum-context-hygiene.md`
- `adr/0012-tool-contract.md`
- `adr/0013-agent-loop.md`
- `adr/0014-csharp-backend-interface.md`
- `adr/0015-session-format.md`
- `adr/0016-workspace-boundary.md`
- `adr/0018-addendum-branching-sessions.md`
- `adr/0018-addendum-images.md`
- `adr/0018-session-schema-2.md`
- `adr/0019-xenoatom-terminal-ui.md`
- `adr/0020-acp-sdk-choice.md`
- `adr/0021-per-run-workspaces.md`
- `adr/0022-model-catalog-and-provider-auth.md`
- `adr/0023-first-party-extensions.md`
- `adr/0024-bash-guard.md`
- `adr/0025-verified-edits.md`
- `adr/0026-roslyn-built-in-boundary.md`
- `adr/0028-decision-layer-primitive.md`
- `adr/0029-provider-api-families.md`
- `adr/0030-native-decisions.md`
- `adr/0033-addendum-unknown-window-disables-skills-budgets.md`
- `adr/0034-posix-child-descriptor-isolation.md`
- `adr/0035-tool-environment-pass-through.md`
- `adr/0036-tool-child-credential-shape-strip.md`
- `adr/0037-ci-gate-sized-by-event.md`
- `adr/0038-tool-child-git-config-family.md`
- `adr/0039-mermaid-terminal-library.md`
- `adr/0040-hook-based-extensibility-on-observables.md`
- `adr/0041-net11-target-frameworks.md`
- `adr/0042-contract-closed-sets.md`
- `adr/0043-contract-unions.md`
- `adr/0044-decision-model-ownership.md`
- `adr/0045-decision-model-package.md`
- `adr/0046-web-search-layers.md`
- `adr/0047-semantic-index-warm-at-session-start.md`
- `adr/0048-prompt-overlays.md`
- `adr/0049-semantic-search-watcher-structure-sqlite.md`

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. Adjusting the CI capacity retry
  threshold is workflow policy inside the card's scope, not a change to product architecture, contracts
  or dependencies.
