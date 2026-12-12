## MODIFIED Requirements

### Requirement: Stale reads

The loop SHALL keep one read ledger per harness, covering the history it carries, and SHALL stamp a view of it into each run's `ToolContext`. A successful text `read` SHALL record the canonical path, a SHA-256 digest of the file's LF-normalised text and the tool call id. The newest read of a path SHALL be the live version; every earlier read result of that path SHALL be superseded. `edit` and `write` SHALL compare the digest of the text they read (inside the file mutation queue) with the live version and SHALL refuse with an instructing error result when the live version was invalidated by a published mutation (from the file tools or bash) or when the digest differs because the file changed out of band. An `edit` retried over the excerpt its last refusal handed out SHALL apply instead of being refused: the exact match SHALL lie inside that excerpt, and the file SHALL still be the version the excerpt was taken from, so the licence covers exactly the lines the model was shown and nothing else; such a result SHALL say the file had changed after the last read. Every other stale `edit` SHALL be refused, one that matches only a normalized or indent tier included. The refusal SHALL name the path and say the file changed after the last read. `edit`'s refusal SHALL also carry the current text around the target — the lines the edit would touch in the file as it now stands, with their line numbers in the format `read` numbers lines — and tell the model to base `old_text` on them and retry, so the retry costs no read step first; the target SHALL be the match the edit selected, `start_line`'s narrowing included, or the closest region when the tiers found nothing, and an `old_text` that still matches several places SHALL keep its ambiguity — every match's start line listed, no excerpt handed out and the model told to re-read — instead of one candidate's excerpt. When nothing in the current file resembles `old_text`, `edit`'s refusal SHALL instead tell the model to re-read and base `old_text` on the current text, as `write`'s refusal SHALL always do for the content it is given. A path with no read record SHALL NOT be refused, and tools executed outside a run SHALL keep today's behaviour. On resume the ledger SHALL be seeded from the loaded history with unknown versions, so the first edit of a previously read path requires a re-read. Superseded read results SHALL be replaced in the in-memory history that builds the next request by a one-line notice naming the path, so the request and the compaction estimate both see it; the session file SHALL keep the original entry.

#### Scenario: An edit based on a read before the edit is refused

- **GIVEN** a run that read a file and then edited it successfully
- **WHEN** the model edits the same file again with the text that edit already replaced
- **THEN** the second edit is refused, the message names the path and says it changed after the last read, and the file is untouched

#### Scenario: A stale edit refusal carries the current excerpt

- **GIVEN** a run that read a file which then changed, and an `old_text` from the read that no longer matches the file exactly
- **WHEN** the model edits the file
- **THEN** the refusal carries the current lines around the target with their line numbers, and an edit of that text against the excerpt succeeds in the next call without a `read` in between

#### Scenario: The stale excerpt follows start_line's choice

- **GIVEN** a stale `old_text` that matches several places in the current file and a `start_line` within 3 lines of exactly one of them
- **WHEN** the model edits the file
- **THEN** the refusal carries that match's current lines with their line numbers, and an edit of that text retried with the same `start_line` applies there without a `read` in between

#### Scenario: A stale edit that stays ambiguous hands out no excerpt

- **GIVEN** a stale `old_text` that matches several places in the current file with no `start_line` narrowing to one of them
- **WHEN** the model edits the file
- **THEN** the refusal names the path, says it changed after the last read, lists every match's start line and asks for a re-read, and none of the candidates is licensed

#### Scenario: An exact match outside the excerpt is still refused

- **GIVEN** a stale edit whose refusal handed out the target's lines, and an `old_text` that matches the current file exactly elsewhere
- **WHEN** the model edits the file with that other text
- **THEN** the edit is refused, because the licence covers the excerpt's lines and no others

#### Scenario: The excerpt licenses nothing after a further change

- **GIVEN** a stale edit whose refusal handed out the target's lines, and the file changed again since
- **WHEN** the model retries with the excerpt's text
- **THEN** the edit is refused with the refusal for the newer version, because the excerpt was taken from an older one

#### Scenario: A stale edit whose text only matches a fuzzy tier is refused

- **GIVEN** a run that read a file which then changed, and an `old_text` that matches the current file only after normalization or re-indentation
- **WHEN** the model edits the file
- **THEN** the edit is refused with the numbered current excerpt and the file is unchanged

#### Scenario: A stale edit with nothing resembling the target asks for a re-read

- **GIVEN** a run that read a file which then changed beyond recognition
- **WHEN** the model edits it with the old text
- **THEN** the refusal names the path, says it changed after the last read and tells the model to re-read

#### Scenario: A re-read allows the edit

- **GIVEN** a refused stale edit
- **WHEN** the model reads the file again and retries with the current text
- **THEN** the edit succeeds

#### Scenario: An out-of-band change is caught

- **GIVEN** a read and a change written by a process that publishes no file-change event
- **WHEN** the model edits using the pre-change text
- **THEN** the digest mismatch refuses the edit with the same instructing message

#### Scenario: The stale copy leaves the request

- **GIVEN** a run that read 2,000 lines and then edited the file
- **WHEN** the next request is built
- **THEN** the old read result is a one-line stale notice, the session entry still holds the original text, and the request is at least 4,000 estimated tokens smaller

#### Scenario: Resume requires one re-read

- **GIVEN** a resumed session whose history contains a read of a file
- **WHEN** the model edits that file before reading it again
- **THEN** the edit is refused and asks for a re-read

#### Scenario: A never-read path is unchanged

- **GIVEN** a run that has not read a file
- **WHEN** the model edits it with text that matches
- **THEN** the edit succeeds exactly as before
