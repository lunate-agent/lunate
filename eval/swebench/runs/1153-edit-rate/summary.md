# SWE-bench first run — 1153-edit-rate

Dataset: `SWE-bench/SWE-bench_Verified` (`test`), subset: 4 instances.
Cost cap: $7.50; reported spend: $0.0252.

| Arm | Model | Decision model | Framing | Tools | Print overlay | Tier | Resolved | Spend | Steps | In / out tokens | Explore / edit / verify / after-fix | Failed edits | Search calls | Wall time | $/resolved | Failures | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| semantic-search-off | `opencode-go/gpt-6-luna` | — | none | all tools | off | frontier | 3/4 | $0.0252 | 102 | 574,518 / 13,373 | 43/20/8/31 | 3/20 (15.0%) | 0 | 263.0s | $0.0084 | 1 | complete |

Provider balance for 'opencode-go': 9% of the weekly quota remaining at https://opencode.ai/inference/go/v1/usage (resets at 2026-12-14T00:00:00.000Z).

## Steps and tokens by phase

Each step is one model call, and the four phases partition the arm's `Steps`: `explore` is every step before the run's first edit — reading, searching, and the failing run that reproduces the issue — `edit` a step that edited, `verify` a step that ran a test after that first edit, and `after-fix` the rest of the steps a fix left behind.

| Arm | Explore | Edit | Verify | After fix |
| --- | --- | --- | --- | --- |
| semantic-search-off | 43 steps, 208,412 / 4,248 | 20 steps, 149,795 / 4,639 | 8 steps, 38,340 / 659 | 31 steps, 177,971 / 3,827 |
