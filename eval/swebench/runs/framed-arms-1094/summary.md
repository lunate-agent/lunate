# SWE-bench first run — framed-arms-1094

Dataset: `SWE-bench/SWE-bench_Verified` (`test`), subset: 50 instances.
Cost cap: $3.00; reported spend: $2.1590.

| Arm | Model | Decision model | Framing | Tools | Tier | Resolved | Spend | Steps | Search calls | Wall time | $/resolved | Failures | Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| framed | `opencode-go/deepseek-v4.1-flash` | — | `framings/swebench-task-template.md` | all tools | budget | 12/50 | $0.6799 | 1880 | 0 | unknown | $0.0567 | 44 | complete |
| framed-minimal | `opencode-go/deepseek-v4.1-flash` | — | `framings/swebench-task-template.md` | read,write,edit,bash | budget | 10/50 | $0.6924 | 1827 | 0 | unknown | $0.0692 | 45 | complete |
| off-fresh | `opencode-go/deepseek-v4.1-flash` | — | none | all tools | budget | 8/50 | $0.7868 | 2132 | 0 | unknown | $0.0983 | 45 | complete |
