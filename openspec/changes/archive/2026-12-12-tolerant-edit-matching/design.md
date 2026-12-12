## Context

`edit` matches `old_text` in three tiers and, on a stale read, refuses before it reads a line
(`src/Lunate.Coding/Tools/EditTool.cs`). The read ledger that produces the refusal lives in
`Lunate.Agent` and knows the path but not `old_text`, so the refusal cannot carry an excerpt today;
tier 3 is skipped for whitespace-significant files by `EditMatcher.IsWhitespaceSignificant`
(`src/Lunate.Coding/Tools/EditMatcher.cs`), which is the file type every SWE-bench instance is made
of. The benchmark report already reads each row's `trajectory.jsonl` and splits its steps into phases
(`scripts/eval/swebench_phases.py`); the edit-call outcome is in the same stream and is not counted.

## Goals / Non-Goals

**Goals:**

- An `edit` refused for a stale read can be retried from the refusal itself, without a `read` step.
- A whitespace-significant file gets the indent tier when the block is a uniformly shifted copy, and
  never when the match would move the block into a different nesting.
- A not-found refusal names the closest candidate lines with their line numbers.
- The summary reports failed edit steps over edit steps per arm, from the same class of rows the phase
  split uses, and reports unknown where there is no stream.

**Non-Goals:**

- Similarity/fuzzy matching beyond the existing tiers; no Levenshtein tier.
- Any change to `write`'s refusal content, which has no `old_text` to rebase.
- Re-running the benchmark in this change: the rate is a measured number the next run produces.

## Decisions

**The excerpt is composed by the edit tool, not the ledger.** `ReadLedger.Check` keeps returning the
fact ("`<path>` changed after your last read …"), and `EditTool` appends the excerpt from the file
text it just read under the mutation queue. Alternative: teach the ledger about `old_text` — rejected,
because the ledger is per-harness state and the excerpt is per-call; and teaching it about either
would put matching logic in `Lunate.Agent`, which owns no edit tiers.

```text
edit(args) ──> resolve ──> read raw text (mutation queue)
                              │
                              ├─ ledger.Check -> refusal ──> locate target (the selected match, else closest)
                              │                              └─ excerpt with line numbers + "base old_text on it"
                              │                              └─ nothing resembles it ──> "re-read it"
                              └─ tiers 1..3 ──> one match ──> verification ──> write
                                            └─ none ──> "not found; closest region" with line numbers
```

**The licence is the excerpt, not the file.** A retry may apply only as an exact match inside the
line range the last refusal handed out, from the same file version (the ledger keeps that version's
digest beside the range and drops the licence on any read, write or further refusal). Alternatives:
let any exact match apply under a stale read — rejected, because the ledger's guarantee is about the
model's view, not the text: a file changed out of band and restored to its old bytes still has to be
re-read, which `OwnWriteReadVersionTests.A_refused_write_does_not_refresh_an_invalidated_read` pins;
let the refusal consume the guard for the whole file — rejected, because one refusal would then
license every later edit from stale memory, fuzzy tiers included.

**The target is located with the same tier machinery.** The excerpt is the window the tiers would
have picked: the first exact match, else the first normalized match, else the first indent match, else
the closest window by trimmed-equal lines. That keeps one definition of "where the edit is" and makes
the excerpt the retry text, not a guess about the model's intent. When the tiers found several
matches, `start_line` narrows them exactly as it does for the edit itself, and the excerpt is the
match that survived the narrowing — the block the edit would have touched. A tier that still has
several matches hands out no excerpt at all: one candidate's lines would licence an edit of a block
the model never chose, so the refusal keeps the ambiguity, lists every match's start line, licenses
nothing and asks for a re-read. Alternative: use `start_line` as the only source — rejected, because
the stale failure is usually an edit with no `start_line`, and with no match at all the closest region
is the only thing left to show. Alternative: show the first candidate when the edit stays ambiguous
— rejected; a retry over that excerpt would edit the wrong block.

**Whitespace-significant files accept only a uniform offset.** Tier 3 for `.py`, `.yaml`, `.yml`,
`.mk` and `Makefile` requires the leading-whitespace offset to be identical on every non-blank line of
the window, which is exactly "the block is the same code, shifted". The tier's existing rule — anchor
the re-indent on the first non-blank line and ignore every other line's indent — is kept for files
where indentation is cosmetic (C#, JSON, Markdown), so no existing C# behaviour changes. Alternative:
enable the tier unchanged for Python — rejected; a window with a trimmed-equal first line and a
differently indented body would be re-indented as if the body were at the anchor's depth, i.e. the
edit lands in a different block, the case the card's "cannot match the wrong location" names.

**The report counts steps, not calls.** The spec asks for failed edit steps over edit steps, so a step
is an edit step when it issued an `edit`/`write` call (which is also what the `edit` phase counts) and
a failed edit step when all of its edit calls errored. A step that failed once and succeeded once is
still an edit that landed, and the #1139 trajectories contain no such step, so the two definitions
agree on the data that motivated the card. `tool_call_start` names the call and its step; the result
whose error flag is set closes it. Alternative: count failed calls over edit calls — rejected as not
the card's metric, and a step is what costs a model call.

**Rendering goes beside the arm's step totals.** The main arm table gains a `Failed edits` column
(`13/117 (11.1%)`, or `unknown`), and `summary.json` arms carry `editSteps` and `failedEditSteps` so a
merge pass over an existing run tree recomputes them from the rows. Alternative: a section of its own —
rejected; one number per arm does not need a table, and the card asks for it beside the totals.

## Risks / Trade-offs

- [A stale excerpt whose target is mislocated sends the model to the wrong lines] -> The excerpt is
  labelled as the closest region and only printed when it resembles `old_text`; the retry still goes
  through the tier match, so a wrong excerpt fails to apply instead of corrupting the file.
- [The uniform-offset rule refuses an edit the old tier would have applied] -> It refuses exactly
  where applying would change nesting; the refusal now carries the candidate lines, so the next call
  is a corrected `old_text`, not another read.
- [The rate counts a step's failed subagent edit] -> Nested calls are attributed to the step that
  issued them, as the phase split already does, so the numerator and denominator stay consistent with
  the `edit` phase count.
- [An old summary renders the new column as unknown] -> Intended: the field is absent, not zero, and
  the renderer prints `unknown` exactly as it does for the token lanes and the phase split.

## Migration Plan

No data migration. A run recorded before this change renders `unknown` for the failed-edit rate; the
next run's rows carry the counts. No settings key, no session format change, no public API change.

## Open Questions

None. This change records no new ADR: it amends a tool's matching contract and a report metric, both
carried by the `agent-files` and `benchmark-harness` deltas, and changes no loop, protocol or
dependency decision.
