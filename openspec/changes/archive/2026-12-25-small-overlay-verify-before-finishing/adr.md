# ADR Review Manifest

- Status: completed
- Review date: 2025-12-22

## Review Summary

ADR review completed for this change. The change applies ADR-0048's existing prompt-overlay
decision (a shipped `small` class overlay selected by `profiles.<id>.promptClass`) to the text of
the overlay; no new durable architectural decision is introduced.

## In-Force ADRs Reviewed

- [ADR-0048: The prompt is a minimal base plus layers, chosen per model class and mode](../../../adr/0048-prompt-overlays.md)
  — the class overlay is embedded, opt-in through the profile's class selection, covered by the
  1,000-token budget, and measured before it is recommended.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced.
