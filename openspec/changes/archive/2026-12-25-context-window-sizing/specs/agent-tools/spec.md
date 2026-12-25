## MODIFIED Requirements

### Requirement: Tool output truncation

Every tool result SHALL be admitted through one path before it enters the model's history. The spill threshold SHALL derive from the model's context window with a floor of 2,000 estimated tokens at or below a 32,768-token window, one extra estimated token per 16 tokens above that baseline, and a cap of 16,000 estimated tokens; a token is estimated as UTF-8 bytes / 4. An explicit `output.spillThresholdTokens` setting overrides the derived value in both directions, and an unknown or unmapped window uses the 2,000-token floor. A result whose model-facing text exceeds the run's resolved spill threshold or `output.toolResultLimit` characters (default 30,000) SHALL have its full model-facing text written to the session's spill file and SHALL be sent as a bounded preview plus a pointer. The preview SHALL keep at most the first 10 and last 10 lines within 2,000 characters and the pointer SHALL state the omitted character count, the estimated tokens, the line count and the absolute spill path (all counts culture-invariant) and SHALL tell the model to read the file with `offset` and `limit`. The spill file SHALL live at `<sessions-dir>/<session-id>/tool-output/<run>-<seq>.txt`, owner-only, LF, UTF-8 without BOM, with a 64 MB ceiling; `read` SHALL serve it for the owning session and for a resume of that session. For a session-owned spill file, `read` SHALL return one bounded page at a time, with the complete model-facing result at or below the run's resolved spill threshold using the spill step's UTF-8-bytes-divided-by-four estimate. Each page SHALL contain an exact contiguous text slice from the file and SHALL carry an explicit next offset or line in its result when more content remains; the model SHALL continue with another `read` call using that continuation, not a separate continuation tool or a pointer telling it to find the rest in a file. A read of a known spill file under the session's `tool-output/` directory SHALL be exempt from spill admission. The exemption SHALL match the resolved absolute path of a known spill file, not an arbitrary path prefix. No page from such a read SHALL be replaced by a spill pointer. A result at or under both limits SHALL pass through unchanged. Without a session, or when the spill write fails or the text is too large to spill, `ToolOutput.Truncate` SHALL bound the text by `output.toolResultLimit` (default 30,000 characters): output at or under the limit SHALL pass through unchanged; longer output SHALL keep the first half and last half of the budget with a marker stating the omitted character count (culture-invariant) and, when a spill file was written, its absolute path. A failed write SHALL never fail the tool: the result is still delivered and the failure is a notice. Cut points SHALL never split a UTF-16 surrogate pair; limits smaller than the marker SHALL degrade gracefully without throwing.

#### Scenario: Short output passes through

- **GIVEN** output within both limits
- **WHEN** it is admitted
- **THEN** the same string is returned unchanged

#### Scenario: Long output is cut in the middle with a marker

- **GIVEN** output longer than the limit that cannot be spilled (no session, or the write failed)
- **WHEN** it is bounded
- **THEN** the result contains the head, the marker with the omitted count and the tail, and the omitted count matches the removed characters

#### Scenario: The full output survives in a spill file

- **GIVEN** a session run and a tool result larger than the configured threshold
- **WHEN** the result is admitted
- **THEN** the full text is written to a file in the session's own directory, the pointer names that absolute path, and successive `read` calls using each returned continuation make the full content reachable

#### Scenario: A result over the token threshold spills under the character cap

- **GIVEN** a session run, a 9,000-character tool result and the default limits
- **WHEN** the result is admitted
- **THEN** the full text is in the spill file, the in-band text is a preview and pointer, and the request is under 700 estimated tokens

#### Scenario: The pointer names the file and what it omitted

- **GIVEN** a spilled result
- **WHEN** the in-band text is inspected
- **THEN** it states the omitted characters, the estimated tokens, the line count and the absolute path, and tells the model to read with offset and limit

#### Scenario: The model can read the spill file

- **GIVEN** a spill file written by the session's run
- **WHEN** the model calls `read` on the path from the marker
- **THEN** the call succeeds and returns a bounded page carrying its continuation when more content remains, and a `read` of a path outside the session's `tool-output` directory is still refused

#### Scenario: A resumed session can read it too

- **GIVEN** a session with a spilled result, loaded again
- **WHEN** its history is reconstructed and `read` opens the marker's path
- **THEN** the file still holds the full text and the read succeeds

#### Scenario: A result over the character cap also spills

- **GIVEN** a result longer than `output.toolResultLimit` but with a high token threshold
- **WHEN** it is admitted
- **THEN** it spills and the pointer says so, rather than falling back to a 30,000-character body

#### Scenario: No spill without a session

- **GIVEN** a `--no-session` run and a result over both limits
- **WHEN** the result is admitted
- **THEN** no file is written and the in-band text keeps the head/tail marker in its count-only form

#### Scenario: A failed spill never fails the tool

- **GIVEN** a session directory that cannot be written
- **WHEN** a result over the threshold is admitted
- **THEN** the tool result is still delivered with the count-only marker and the failure is reported as a notice, not a tool error

#### Scenario: Cut points never split surrogate pairs

- **GIVEN** output whose cut points fall inside an emoji
- **WHEN** it is bounded
- **THEN** the result contains no lone surrogate halves

#### Scenario: A spill read is bounded and carries its continuation
- **GIVEN** a known spill file whose content exceeds one page
- **WHEN** the model reads it
- **THEN** the result contains at most the run's resolved spill-threshold estimated-token bound and an explicit next offset or line, and does not tell the model to find the remainder in another file

#### Scenario: A spill read is exempt from spill admission
- **GIVEN** a known spill file under the session's `tool-output/` directory
- **WHEN** a page is returned by `read`
- **THEN** the page is returned directly and is not replaced by a spill pointer

#### Scenario: The model reads a spill to completion
- **GIVEN** a session-owned spill file with approximately 50,000 estimated tokens
- **WHEN** the model repeatedly calls `read` using each page's continuation until no continuation remains
- **THEN** every byte of the file is reachable, the pages join to the original text exactly, and no `read` result is a spill pointer

#### Scenario: The spill threshold scales with the context window

- **GIVEN** model catalog entries with 32,000, 128,000 and 1,000,000 token context windows
- **WHEN** each run resolves its spill threshold
- **THEN** the thresholds equal the documented formula values (2,000, 7,952 and the 16,000 cap), monotonically increasing, and a 32k model resolves to exactly 2,000

#### Scenario: An unknown window keeps the floor and an override wins both ways

- **GIVEN** an unknown or unmapped model and, separately, settings that set `output.spillThresholdTokens` below and above the derived value
- **WHEN** each run resolves its spill threshold
- **THEN** the unknown model uses the 2,000-token floor, and each explicit setting wins over the derived value
