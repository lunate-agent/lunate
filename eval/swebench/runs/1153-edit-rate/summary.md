# SWE-bench first run — 1153-edit-rate

Dataset: `SWE-bench/SWE-bench_Verified` (`test`), subset: 4 instances.
Cost cap: $7.50; reported spend: $0.0402.

| Arm | Model | Decision model | Framing | Tools | Print overlay | Tier | Resolved | Spend | Steps | In / out tokens | Explore / edit / verify / after-fix | Failed edits | Search calls | Wall time | $/resolved | Failures | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| semantic-search-off | `opencode-go/gpt-6-luna` | — | none | all tools | off | frontier | 3/4 | $0.0402 | 128 | 894,421 / 18,355 | 53/20/8/47 | 4/20 (20.0%) | 0 | 333.0s | $0.0134 | 2 | complete |

Provider balance for 'opencode-go': 17% of the weekly quota remaining at https://opencode.ai/inference/go/v1/usage (resets at 2026-12-14T00:00:00.000Z).

## Steps and tokens by phase

Each step is one model call, and the four phases partition the arm's `Steps`: `explore` is every step before the run's first edit — reading, searching, and the failing run that reproduces the issue — `edit` a step that edited, `verify` a step that ran a test after that first edit, and `after-fix` the rest of the steps a fix left behind.

| Arm | Explore | Edit | Verify | After fix |
| --- | --- | --- | --- | --- |
| semantic-search-off | 53 steps, 295,077 / 6,502 | 20 steps, 170,817 / 5,521 | 8 steps, 59,295 / 873 | 47 steps, 369,232 / 5,459 |
