# ADR Review Manifest

- Status: completed
- Review date: 2026-12-12

## Review Summary

ADR review completed for this change; the `adr/` folder was read and the in-force set was walked
through its `Supersedes` links. The change narrows nothing at the architecture level: it amends the
`edit` tool's matching contract (which file types get the indent tier, and what a refusal carries),
and adds one derived number to the benchmark report. Neither is a loop, protocol, dependency or
contract-set decision.

## In-Force ADRs Reviewed

- `adr/0012-tool-contract.md` — the change stays inside the tool contract: `edit`'s schema, name,
  risk and `Details` are untouched, and the refusal is a `ToolResult` with `IsError` set, as before.
- `adr/0016-workspace-boundary.md` — path resolution is untouched; the excerpt is read from the file
  the tool already resolved inside the workspace.
- `adr/0003-loop-own-vs-maf-harness.md` — the loop runs tools and no new tool-side special case is
  added; the stale-read ledger keeps its place and `edit` composes the excerpt itself.
- `adr/0025-verified-edits.md` — verification still runs on the staged content of a matched edit; the
  tier that matched changes, the verification seam does not.
- `adr/0013-agent-loop.md` — the stale-read refusal is still an ordinary tool result the loop reports.
- `adr/0048-prompt-overlays.md` — the failed-edit rate is a report reading of the same event stream
  the overlay's phase gate is read from; it adds no prompt layer and no step classification change.
- `adr/0015-session-format.md` — no session entry, no golden file and no fixture under
  `tests/fixtures/sessions/` is touched.

## New Durable ADRs Created

- None. The tool-contract amendment is carried by the `agent-files` and `agent-tools` deltas, and the
  report metric by the `benchmark-harness` delta; the maintainer's card #1146 is the approval for
  both, so no new record and no supersession is needed.
