## 1. The card body (test-first)

- [x] 1.1 Add the failing assertions to `scripts/nightly-issue-test.sh`: a filed card's body carries a
      `## Maintainer steps` heading with the rerun-and-comment instruction under it, and the prose above
      that heading does not carry the instruction; the card still names the failing step and the tests.
- [x] 1.2 Move the flake instruction in `issue_body()` (`scripts/nightly-issue.sh`) out of the triage
      paragraph and under a `## Maintainer steps` heading after it; update the function's comment.
- [x] 1.3 Say in `CONTRIBUTING.md`'s reporter paragraph that the rerun-and-comment instruction is a
      maintainer step, so a reader of the prose knows which instruction a card expects of a person.

## 2. Verification

- [x] 2.1 `bash scripts/nightly-issue.sh --self-test` green, with the new assertions shown red before 1.2.
- [x] 2.2 `openspec validate ci-card-maintainer-steps --type change --strict`, `openspec validate --all
      --strict`, `dotnet csharpier check .` and the docs checks green.
- [x] 2.3 Write `changes/<pull-request>.md` under `### Fixed`.

## 3. Archive

- [x] 3.1 Sync the `ci-pipeline` delta.
- [x] 3.2 Archive the change as the branch's last commit.
