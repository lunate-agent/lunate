## 1. The framing file and the pinned definition

- [ ] 1.1 Add `eval/swebench/framings/swebench-task-template.md`: a comment naming mini-swe-agent
  2.4.6's `minisweagent/config/benchmarks/swebench.yaml` as the template it is equivalent to (and
  the one deliberate difference: Lunate has no in-session submit command, so the stop is stated),
  then the workflow, the boundaries and the stop, with the issue at `{{problem_statement}}`.
- [ ] 1.2 Replace the pinned arms in `eval/swebench/run.json` with exactly `framed`,
  `framed-minimal` and `off-fresh`, on the one budget model; `framed` names the template and all
  tools, `framed-minimal` names the same template and `tools` exactly `read`, `write`, `edit`,
  `bash`, `off-fresh` is the old off arm's configuration unchanged (semanticSearch off, no framing,
  no tools). Set `limits.maxCostUsd` and the recorded baseline `costLimitUsd` to 3.

## 2. The adapter applies the framing and the tool selection

- [ ] 2.1 `--framing <file>` renders the instance's `prompt.md` from the template with the problem
  statement substituted; a missing file or a template with no `{{problem_statement}}` is a usage
  error before Docker is checked; without the flag the prompt stays the bare issue text.
- [ ] 2.2 `--tools <list>` is normalised (comma separated, no empty name) and passed into the
  container, whose script adds `--tools <list>` to the `lunate` argv; without the flag no flag is
  passed. `--help` documents both.
- [ ] 2.3 The adapter's `run.json` records the framing and tool selection the instance ran with.

## 3. The orchestrator carries an arm's framing and tool selection

- [ ] 3.1 Validate the new arm fields in `load_definition`: a framing is a non-empty path, a tool
  selection is a non-empty list of unique non-empty names, and a `mini-swe-agent` arm names neither.
- [ ] 3.2 Resolve an arm's framing against the definition's directory and pass it, and the joined
  tool selection, to the adapter; an arm without either passes no flag.
- [ ] 3.3 Record `framing` and `tools` on every instance row and arm report (`null`/`all tools` when
  the arm carries neither) and render both as columns of `summary.md`.

## 4. Tests

- [ ] 4.1 Adapter: `--framing` renders the prompt and the run record names it; a template without
  the placeholder and a missing file are refused with no container; `--tools` reaches the in-image
  `lunate` argv exactly, and no `--tools` is passed without the flag.
- [ ] 4.2 Definition: the pinned arms are `framed`, `framed-minimal`, `off-fresh` under the US$3.00
  cap; the framing path resolves to a committed file whose comment names mini-swe-agent's template
  and whose text carries the workflow, the boundaries, the stop and the placeholder; a framing or
  tools on a baseline arm, and an empty tool selection, are refused; `off-fresh` differs from the
  old off arm only in its name and note.
- [ ] 4.3 Orchestrator: `framed-minimal` passes exactly `--tools read,write,edit,bash`; `framed`
  passes `--framing <committed file>` and no `--tools`; `off-fresh` passes neither; every instance
  row and arm report records `framing` and `tools`, and the rendered summary shows both.
- [ ] 4.4 Keep the on-home tests green with their own on-arm fixture, since the pinned definition no
  longer names an on arm. Run only `tests/scripts/test_swebench_adapter.py`,
  `test_swebench_adapter_preflight.py`, `test_swebench_arms.py` and `test_swebench_run.py`.

## 5. Documentation and archive

- [ ] 5.1 Update `eval/README.md`: the three arms, the framing file and its equivalence comment, the
  two adapter flags, the summary's framing/tools columns, the US$3.00 cap.
- [ ] 5.2 Write `changes/<pull-request-number>.md`; run `dotnet csharpier format .` and
  `dotnet csharpier check .` (no C# change, but the gate runs it).
- [ ] 5.3 Run `openspec validate swebench-framed-arms --type change --strict`, then the sync and
  archive workflows; the archive is the branch's last commit.
