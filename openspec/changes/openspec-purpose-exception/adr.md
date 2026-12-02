# ADR Review Manifest

- Status: completed
- Review date: 2026-12-02

## Review Summary

ADR review completed for this change. The change amends a repository workflow rule and the Python guard
that enforces it: a change may edit a spec's `## Purpose` section directly when it alters the
capability's scope, requirements stay delta-only, and `scripts/check-spec-archive.py` allows a
Purpose-only hunk. No project dependency, tool loop, tool contract, protocol or store format changes,
so no in-force ADR is touched or revisited.

## In-Force ADRs Reviewed

- ADR-0041 — net11.0 single target; no project, target framework or package change.
- ADR-0043 — the contract's closed sets over case records; the guard is a Python script and touches no
  C# type.
- ADR-0045 — the decision model's ownership; not touched by a workflow rule.

No in-force ADR governs `openspec/specs/**`, the verify gate's tree checks or the documentation
workflow rule, so none constrains this change.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced. The rule is recorded in the
  `repo-quality` spec, where the neighbouring OpenSpec workflow rules already live.
