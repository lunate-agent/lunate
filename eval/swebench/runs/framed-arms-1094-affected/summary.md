# SWE-bench first run — framed-arms-1094-affected

Dataset: `SWE-bench/SWE-bench_Verified` (`test`), subset: 15 instances.
Cost cap: $1.00; reported spend: $0.6755.

| Arm | Model | Decision model | Framing | Tools | Tier | Resolved | Spend | Steps | Search calls | Wall time | $/resolved | Failures | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| framed | `opencode-go/deepseek-v4.1-flash` | — | `framings/swebench-task-template.md` | all tools | budget | 10/15 | $0.1796 | 431 | 0 | 2466.0s | $0.0180 | 5 | complete |
| framed-minimal | `opencode-go/deepseek-v4.1-flash` | — | `framings/swebench-task-template.md` | read,write,edit,bash | budget | 10/15 | $0.2235 | 514 | 0 | 2789.0s | $0.0224 | 6 | complete |
| off-fresh | `opencode-go/deepseek-v4.1-flash` | — | none | all tools | budget | 8/15 | $0.2723 | 685 | 0 | 3133.0s | $0.0340 | 13 | complete |
