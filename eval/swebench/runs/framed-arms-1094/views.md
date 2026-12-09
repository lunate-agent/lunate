# #1094 and #860 — the overlap views

This file composes the committed per-instance rows of five runs into the views the card reads:
[`framed-arms-1094`](summary.json), #1105's collector rerun
[`framed-arms-1094-affected`](../framed-arms-1094-affected/summary.json), and the three #860 arms
[`fifty-instance-off-baseline`](../fifty-instance-off-baseline/summary.json) (`off`),
[`fifty-instance-on-2`](../fifty-instance-on-2/summary.json) (`on`) and
[`fifty-instance-baseline-3`](../fifty-instance-baseline-3/summary.json) (`baseline`).
Every number below is recomputed from those committed rows; no aggregate is copied from a
summary that its rows can settle. Machine-readable rows and the same aggregates are in
[`views.json`](views.json).

**Combined is the headline.** Each Lunate arm on all 50 carries #1105's rerun rows in place of the
instances that arm lost to the Python 3.6 collector defect, and the same rows are filtered to the 27
instances the baseline attempted. The run as it ran and the clean 16 no Lunate arm lost stay beside it
as cross-checks.

**Limit hits are recomputed as `steps == 50`**, the product's own ceiling. The harness's per-row
`limit` field is null in every row of every committed summary, so it is not read; a step count that
reached the ceiling is the record. `views.json` carries the same counts under `limitHits`.

## Combined — all 50 instances

Each framed arm's 15 collector-lost instances are replaced by #1105's rerun rows for the same
instances; `off` and `on` lost none to the collector defect, so their rows stand as they ran.
Without the substitution the same arms read framed 12, framed-minimal 10 and off-fresh 8.

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | n/a | n/a | 27 | 24 | 471 | $0.214433 + 1 unpriced | unknown | n/a | 2388.0 | 0 / 0 | 0 | 0 | fifty-instance-baseline-3 |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 50 | 22 | 1852 | $0.699114 | $0.031778 | 0 | 7429.0 + 3 unknown | 16077743 / 452415 | 28 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 50 | 20 | 1918 | $0.778655 | $0.038933 | 0 | 8228.0 + 3 unknown | 14309517 / 593363 | 27 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `off-fresh` | lunate | none | all tools | 50 | 16 | 2198 | $0.840924 | $0.052558 | 0 | 8604.0 + 3 unknown | 18646349 / 561232 | 38 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `off` | lunate | none | all tools | 50 | 9 | 2139 | $0.796574 | $0.088508 | 0 | 5982.0 + 3 unknown | 18191644 / 570477 | 37 | 0 | fifty-instance-off-baseline |
| `on` | lunate | none | all tools | 50 | 7 | 1873 | $0.718890 | $0.102699 | 0 | 6831.0 + 3 unknown | 16337810 / 499167 | 27 | 0 | fifty-instance-on-2 |

† substituted from [`framed-arms-1094-affected`](../framed-arms-1094-affected/summary.json) after #1105's collector fix (`framed`: 15 row(s); `framed-minimal`: 15 row(s); `off-fresh`: 15 row(s)).
The baseline is mini-swe-agent: it records no `semantic_search` calls (the column reads `n/a`) and no token usage (0 / 0 means not recorded). One matplotlib row is unpriced, so its arm spend is the priced sum plus that row.

## Combined — the 27 instances the baseline attempted

The same combined rows filtered to the baseline's 27, beside the baseline. Eleven of the 15
collector-affected instances are inside this view.

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | n/a | n/a | 27 | 24 | 471 | $0.214433 + 1 unpriced | unknown | n/a | 2388.0 | 0 / 0 | 0 | 0 | fifty-instance-baseline-3 |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 27 | 13 | 954 | $0.361259 | $0.027789 | 0 | 3984.0 + 1 unknown | 7737106 / 229299 | 12 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 27 | 12 | 971 | $0.398512 | $0.033209 | 0 | 4269.0 + 1 unknown | 6975100 / 302666 | 11 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `off-fresh` | lunate | none | all tools | 27 | 9 | 1190 | $0.445402 | $0.049489 | 0 | 4983.0 + 1 unknown | 9753244 / 275127 | 20 | 0 | framed-arms-1094, with framed-arms-1094-affected rows substituted |
| `off` | lunate | none | all tools | 27 | 6 | 1208 | $0.421155 | $0.070193 | 0 | 3163.0 + 1 unknown | 9952933 / 286086 | 21 | 0 | fifty-instance-off-baseline |
| `on` | lunate | none | all tools | 27 | 3 | 888 | $0.316213 | $0.105404 | 0 | 3020.0 + 1 unknown | 7002863 / 215793 | 9 | 0 | fifty-instance-on-2 |

† substituted from [`framed-arms-1094-affected`](../framed-arms-1094-affected/summary.json) after #1105's collector fix (`framed`: 11 row(s); `framed-minimal`: 11 row(s); `off-fresh`: 11 row(s)).
The baseline is mini-swe-agent: it records no `semantic_search` calls (the column reads `n/a`) and no token usage (0 / 0 means not recorded). One matplotlib row is unpriced, so its arm spend is the priced sum plus that row.

| Instance | `baseline` | `framed` | `framed-minimal` | `off-fresh` | `off` | `on` |
| --- | --- | --- | --- | --- | --- | --- |
| `astropy__astropy-12907` | resolved, 12 steps, $0.005287 | resolved, 50 steps, $0.020327 | resolved, 47 steps, $0.020149 | unresolved, 50 steps, $0.015230 | resolved, 50 steps, $0.014930 | unresolved, 37 steps, $0.013469 |
| `astropy__astropy-14365` | resolved, 14 steps, $0.005473 | unresolved, 50 steps, $0.015473 | unresolved, 50 steps, $0.013406 | unresolved, 50 steps, $0.015185 | unresolved, 50 steps, $0.015756 | unresolved, 33 steps, $0.008933 |
| `astropy__astropy-8707` | resolved, 28 steps, $0.011763 | unresolved, 50 steps, $0.016669 | unresolved, 50 steps, $0.022075 | resolved, 50 steps, $0.017498 | resolved, 50 steps, $0.018126 | unresolved, 50 steps, $0.017895 |
| `django__django-11095` | resolved, 15 steps, $0.006601 | resolved, 44 steps, $0.011785 † | resolved, 12 steps, $0.002746 † | resolved, 50 steps, $0.014121 † | unresolved, 42 steps, $0.009822 | unresolved, 34 steps, $0.010773 |
| `django__django-11211` | resolved, 35 steps, $0.013426 | unresolved, 18 steps, $0.007144 † | unresolved, 50 steps, $0.018379 † | unresolved, 50 steps, $0.025110 † | unresolved, 50 steps, $0.018197 | unresolved, 50 steps, $0.022161 |
| `django__django-11477` | unresolved, 18 steps, $0.009947 | unresolved, 50 steps, $0.018893 † | unresolved, 34 steps, $0.014479 † | unresolved, 50 steps, $0.017973 † | unresolved, 50 steps, $0.017368 | unresolved, 13 steps, $0.002894 |
| `django__django-11790` | resolved, 19 steps, $0.007779 | unresolved, 20 steps, $0.007338 † | unresolved, 19 steps, $0.007602 † | unresolved, 25 steps, $0.006179 † | unresolved, 16 steps, $0.004663 | unresolved, 11 steps, $0.003577 |
| `django__django-12050` | resolved, 13 steps, $0.006424 | resolved, 14 steps, $0.005046 † | resolved, 12 steps, $0.002688 † | resolved, 33 steps, $0.009207 † | unresolved, 38 steps, $0.013666 | unresolved, 3 steps, $0.000761 |
| `django__django-12308` | resolved, 18 steps, $0.007744 | unresolved, 50 steps, $0.028295 † | unresolved, 50 steps, $0.028283 † | unresolved, 50 steps, $0.019787 † | unresolved, 50 steps, $0.019386 | unresolved, 50 steps, $0.019203 |
| `django__django-12858` | resolved, 32 steps, $0.009470 | resolved, 31 steps, $0.021544 † | resolved, 45 steps, $0.025599 † | unresolved, 50 steps, $0.016667 † | unresolved, 50 steps, $0.018641 | unresolved, 47 steps, $0.019826 |
| `django__django-13128` | resolved, 25 steps, $0.009821 | unresolved, 50 steps, $0.021147 † | unresolved, 50 steps, $0.029454 † | unresolved, 50 steps, $0.032932 † | unresolved, 50 steps, $0.022273 | unresolved, 24 steps, $0.008267 |
| `django__django-13363` | resolved, 9 steps, $0.004572 | resolved, 38 steps, $0.010793 † | resolved, 38 steps, $0.009910 † | resolved, 50 steps, $0.017781 † | unresolved, 50 steps, $0.016316 | unresolved, 40 steps, $0.013323 |
| `django__django-13568` | resolved, 13 steps, $0.005295 | resolved, 38 steps, $0.013506 † | resolved, 49 steps, $0.015368 † | unresolved, 50 steps, $0.014449 † | unresolved, 50 steps, $0.015410 | unresolved, 50 steps, $0.016188 |
| `django__django-13810` | resolved, 11 steps, $0.006212 | resolved, 18 steps, $0.010677 † | resolved, 22 steps, $0.010861 † | resolved, 50 steps, $0.030621 † | unresolved, 50 steps, $0.021136 | unresolved, 50 steps, $0.015782 |
| `django__django-14034` | resolved, 31 steps, $0.017625 | unresolved, 50 steps, $0.015600 | unresolved, 50 steps, $0.024274 | unresolved, 50 steps, $0.015603 | unresolved, 50 steps, $0.015359 | unresolved, 50 steps, $0.015584 |
| `django__django-14349` | resolved, 10 steps, $0.005590 | resolved, 14 steps, $0.005441 | resolved, 17 steps, $0.009173 | resolved, 42 steps, $0.015186 | unresolved, 50 steps, $0.019277 | unresolved, 37 steps, $0.015170 |
| `django__django-14559` | resolved, 8 steps, $0.003828 | resolved, 14 steps, $0.004224 | resolved, 36 steps, $0.008023 | resolved, 39 steps, $0.009507 | unresolved, 50 steps, $0.013988 | unresolved, 19 steps, $0.006506 |
| `django__django-14792` | resolved, 19 steps, $0.015096 | resolved, 50 steps, $0.024952 | unresolved, 50 steps, $0.026361 | unresolved, 50 steps, $0.023482 | unresolved, 50 steps, $0.024099 | unresolved, 50 steps, $0.021404 |
| `django__django-15128` | resolved, 22 steps, $0.012903 | unresolved, 50 steps, $0.016762 | unresolved, 50 steps, $0.027840 | unresolved, 50 steps, $0.016227 | unresolved, 50 steps, $0.017067 | unresolved, 50 steps, $0.015761 |
| `django__django-15380` | resolved, 13 steps, $0.005148 | unresolved, 50 steps, $0.020758 | resolved, 37 steps, $0.008713 | unresolved, 50 steps, $0.016140 | resolved, 50 steps, $0.020602 | resolved, 41 steps, $0.012672 |
| `django__django-15572` | resolved, 11 steps, $0.004712 | resolved, 20 steps, $0.008290 | resolved, 18 steps, $0.005722 | resolved, 27 steps, $0.008082 | resolved, 16 steps, $0.004568 | resolved, 11 steps, $0.003661 |
| `django__django-15930` | resolved, 24 steps, $0.011860 | unresolved, 50 steps, $0.015699 | unresolved, 50 steps, $0.018245 | unresolved, 50 steps, $0.018836 | unresolved, 50 steps, $0.016689 | unresolved, 21 steps, $0.008333 |
| `django__django-16145` | resolved, 25 steps, $0.007932 | resolved, 34 steps, $0.010809 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.025896 | unresolved, 50 steps, $0.020546 | unresolved, 50 steps, $0.023052 |
| `django__django-16502` | resolved, 27 steps, $0.012740 | unresolved, 50 steps, $0.016968 | unresolved, 50 steps, $0.018250 | unresolved, 50 steps, $0.022290 | unresolved, 50 steps, $0.016776 | unresolved, 32 steps, $0.012180 |
| `django__django-16667` | unresolved, 8 steps, $0.002421 | resolved, 28 steps, $0.007808 | unresolved, 16 steps, $0.005876 | unresolved, 24 steps, $0.005489 | resolved, 46 steps, $0.011969 | unresolved, 16 steps, $0.003773 |
| `django__django-17087` | resolved, 11 steps, $0.004765 | unresolved, 23 steps, $0.005313 | resolved, 19 steps, $0.005246 | resolved, 50 steps, $0.015923 | resolved, 50 steps, $0.014525 | resolved, 19 steps, $0.005064 |
| `matplotlib__matplotlib-22719` | unresolved, 0 steps, unknown | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 |

## All 50 instances — the run as it ran

Each Lunate arm ran all 50; the baseline ran 27 of them, so its row is never padded to 50.
Nine framed arm-instances (the three matplotlib images) never started because the image would
not unpack on the host (`lchown … invalid argument`); they have no prediction and count as
unresolved. The off and on arms' three matplotlib slots never started for the same reason.

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | n/a | n/a | 27 | 24 | 471 | $0.214433 + 1 unpriced | unknown | n/a | 2388.0 | 0 / 0 | 0 | 0 | fifty-instance-baseline-3 |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 50 | 12 | 1880 | $0.679867 | $0.056656 | 0 | 6651.0 + 3 unknown | 16394591 / 460137 | 31 | 15 | framed-arms-1094 |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 50 | 10 | 1827 | $0.692404 | $0.069240 | 0 | 6901.0 + 3 unknown | 13392713 / 532925 | 25 | 15 | framed-arms-1094 |
| `off-fresh` | lunate | none | all tools | 50 | 8 | 2132 | $0.786775 | $0.098347 | 0 | 7914.0 + 3 unknown | 18027792 / 546281 | 35 | 15 | framed-arms-1094 |
| `off` | lunate | none | all tools | 50 | 9 | 2139 | $0.796574 | $0.088508 | 0 | 5982.0 + 3 unknown | 18191644 / 570477 | 37 | 0 | fifty-instance-off-baseline |
| `on` | lunate | none | all tools | 50 | 7 | 1873 | $0.718890 | $0.102699 | 0 | 6831.0 + 3 unknown | 16337810 / 499167 | 27 | 0 | fifty-instance-on-2 |

The baseline is mini-swe-agent: it records no `semantic_search` calls (the column reads `n/a`) and no token usage (0 / 0 means not recorded). One matplotlib row is unpriced, so its arm spend is the priced sum plus that row.

## The 27 instances the baseline attempted — every arm as it ran

Every arm's per-instance rows on the baseline's 27, as each run recorded them, with the
collector-affected rows before the #1105 fix. The combined section above is the headline; this
is the same 27 as the runs stand.

| Instance | `baseline` | `framed` | `framed-minimal` | `off-fresh` | `off` | `on` |
| --- | --- | --- | --- | --- | --- | --- |
| `astropy__astropy-12907` | resolved, 12 steps, $0.005287 | resolved, 50 steps, $0.020327 | resolved, 47 steps, $0.020149 | unresolved, 50 steps, $0.015230 | resolved, 50 steps, $0.014930 | unresolved, 37 steps, $0.013469 |
| `astropy__astropy-14365` | resolved, 14 steps, $0.005473 | unresolved, 50 steps, $0.015473 | unresolved, 50 steps, $0.013406 | unresolved, 50 steps, $0.015185 | unresolved, 50 steps, $0.015756 | unresolved, 33 steps, $0.008933 |
| `astropy__astropy-8707` | resolved, 28 steps, $0.011763 | unresolved, 50 steps, $0.016669 | unresolved, 50 steps, $0.022075 | resolved, 50 steps, $0.017498 | resolved, 50 steps, $0.018126 | unresolved, 50 steps, $0.017895 |
| `django__django-11095` | resolved, 15 steps, $0.006601 | unresolved, 13 steps, $0.003584 | unresolved, 27 steps, $0.006490 | unresolved, 50 steps, $0.012785 | unresolved, 42 steps, $0.009822 | unresolved, 34 steps, $0.010773 |
| `django__django-11211` | resolved, 35 steps, $0.013426 | unresolved, 50 steps, $0.014215 | unresolved, 50 steps, $0.018248 | unresolved, 50 steps, $0.021226 | unresolved, 50 steps, $0.018197 | unresolved, 50 steps, $0.022161 |
| `django__django-11477` | unresolved, 18 steps, $0.009947 | unresolved, 50 steps, $0.022589 | unresolved, 16 steps, $0.006507 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.017368 | unresolved, 13 steps, $0.002894 |
| `django__django-11790` | resolved, 19 steps, $0.007779 | unresolved, 27 steps, $0.009269 | unresolved, 19 steps, $0.005495 | unresolved, 50 steps, $0.013166 | unresolved, 16 steps, $0.004663 | unresolved, 11 steps, $0.003577 |
| `django__django-12050` | resolved, 13 steps, $0.006424 | unresolved, 50 steps, $0.018786 | unresolved, 17 steps, $0.006622 | unresolved, 50 steps, $0.020183 | unresolved, 38 steps, $0.013666 | unresolved, 3 steps, $0.000761 |
| `django__django-12308` | resolved, 18 steps, $0.007744 | unresolved, 50 steps, $0.021610 | unresolved, 50 steps, $0.019798 | unresolved, 50 steps, $0.019870 | unresolved, 50 steps, $0.019386 | unresolved, 50 steps, $0.019203 |
| `django__django-12858` | resolved, 32 steps, $0.009470 | unresolved, 50 steps, $0.013131 | unresolved, 26 steps, $0.008453 | unresolved, 23 steps, $0.007999 | unresolved, 50 steps, $0.018641 | unresolved, 47 steps, $0.019826 |
| `django__django-13128` | resolved, 25 steps, $0.009821 | unresolved, 19 steps, $0.004281 | unresolved, 15 steps, $0.003542 | unresolved, 50 steps, $0.019444 | unresolved, 50 steps, $0.022273 | unresolved, 24 steps, $0.008267 |
| `django__django-13363` | resolved, 9 steps, $0.004572 | unresolved, 17 steps, $0.005300 | unresolved, 41 steps, $0.011246 | unresolved, 50 steps, $0.014808 | unresolved, 50 steps, $0.016316 | unresolved, 40 steps, $0.013323 |
| `django__django-13568` | resolved, 13 steps, $0.005295 | unresolved, 29 steps, $0.008890 | unresolved, 26 steps, $0.006162 | unresolved, 35 steps, $0.011857 | unresolved, 50 steps, $0.015410 | unresolved, 50 steps, $0.016188 |
| `django__django-13810` | resolved, 11 steps, $0.006212 | unresolved, 18 steps, $0.004656 | unresolved, 37 steps, $0.010417 | unresolved, 50 steps, $0.018324 | unresolved, 50 steps, $0.021136 | unresolved, 50 steps, $0.015782 |
| `django__django-14034` | resolved, 31 steps, $0.017625 | unresolved, 50 steps, $0.015600 | unresolved, 50 steps, $0.024274 | unresolved, 50 steps, $0.015603 | unresolved, 50 steps, $0.015359 | unresolved, 50 steps, $0.015584 |
| `django__django-14349` | resolved, 10 steps, $0.005590 | resolved, 14 steps, $0.005441 | resolved, 17 steps, $0.009173 | resolved, 42 steps, $0.015186 | unresolved, 50 steps, $0.019277 | unresolved, 37 steps, $0.015170 |
| `django__django-14559` | resolved, 8 steps, $0.003828 | resolved, 14 steps, $0.004224 | resolved, 36 steps, $0.008023 | resolved, 39 steps, $0.009507 | unresolved, 50 steps, $0.013988 | unresolved, 19 steps, $0.006506 |
| `django__django-14792` | resolved, 19 steps, $0.015096 | resolved, 50 steps, $0.024952 | unresolved, 50 steps, $0.026361 | unresolved, 50 steps, $0.023482 | unresolved, 50 steps, $0.024099 | unresolved, 50 steps, $0.021404 |
| `django__django-15128` | resolved, 22 steps, $0.012903 | unresolved, 50 steps, $0.016762 | unresolved, 50 steps, $0.027840 | unresolved, 50 steps, $0.016227 | unresolved, 50 steps, $0.017067 | unresolved, 50 steps, $0.015761 |
| `django__django-15380` | resolved, 13 steps, $0.005148 | unresolved, 50 steps, $0.020758 | resolved, 37 steps, $0.008713 | unresolved, 50 steps, $0.016140 | resolved, 50 steps, $0.020602 | resolved, 41 steps, $0.012672 |
| `django__django-15572` | resolved, 11 steps, $0.004712 | resolved, 20 steps, $0.008290 | resolved, 18 steps, $0.005722 | resolved, 27 steps, $0.008082 | resolved, 16 steps, $0.004568 | resolved, 11 steps, $0.003661 |
| `django__django-15930` | resolved, 24 steps, $0.011860 | unresolved, 50 steps, $0.015699 | unresolved, 50 steps, $0.018245 | unresolved, 50 steps, $0.018836 | unresolved, 50 steps, $0.016689 | unresolved, 21 steps, $0.008333 |
| `django__django-16145` | resolved, 25 steps, $0.007932 | resolved, 34 steps, $0.010809 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.025896 | unresolved, 50 steps, $0.020546 | unresolved, 50 steps, $0.023052 |
| `django__django-16502` | resolved, 27 steps, $0.012740 | unresolved, 50 steps, $0.016968 | unresolved, 50 steps, $0.018250 | unresolved, 50 steps, $0.022290 | unresolved, 50 steps, $0.016776 | unresolved, 32 steps, $0.012180 |
| `django__django-16667` | unresolved, 8 steps, $0.002421 | resolved, 28 steps, $0.007808 | unresolved, 16 steps, $0.005876 | unresolved, 24 steps, $0.005489 | resolved, 46 steps, $0.011969 | unresolved, 16 steps, $0.003773 |
| `django__django-17087` | resolved, 11 steps, $0.004765 | unresolved, 23 steps, $0.005313 | resolved, 19 steps, $0.005246 | resolved, 50 steps, $0.015923 | resolved, 50 steps, $0.014525 | resolved, 19 steps, $0.005064 |
| `matplotlib__matplotlib-22719` | unresolved, 0 steps, unknown | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 |

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | n/a | n/a | 27 | 24 | 471 | $0.214433 + 1 unpriced | unknown | n/a | 2388.0 | 0 / 0 | 0 | 0 | fifty-instance-baseline-3 |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 27 | 7 | 956 | $0.331402 | $0.047343 | 0 | 2990.0 + 1 unknown | 7748474 / 228784 | 14 | 11 | framed-arms-1094 |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 27 | 6 | 914 | $0.336124 | $0.056021 | 0 | 3005.0 + 1 unknown | 6368715 / 260091 | 10 | 11 | framed-arms-1094 |
| `off-fresh` | lunate | none | all tools | 27 | 5 | 1190 | $0.420028 | $0.084006 | 0 | 4519.0 + 1 unknown | 9817113 / 283666 | 20 | 11 | framed-arms-1094 |
| `off` | lunate | none | all tools | 27 | 6 | 1208 | $0.421155 | $0.070193 | 0 | 3163.0 + 1 unknown | 9952933 / 286086 | 21 | 0 | fifty-instance-off-baseline |
| `on` | lunate | none | all tools | 27 | 3 | 888 | $0.316213 | $0.105404 | 0 | 3020.0 + 1 unknown | 7002863 / 215793 | 9 | 0 | fifty-instance-on-2 |

The baseline is mini-swe-agent: it records no `semantic_search` calls (the column reads `n/a`) and no token usage (0 / 0 means not recorded). One matplotlib row is unpriced, so its arm spend is the priced sum plus that row.

## The clean 16 — the cross-check

The 16 of those 27 that no Lunate arm lost to the collector defect. Excluded: `django__django-11095`, `django__django-11211`, `django__django-11477`, `django__django-11790`, `django__django-12050`, `django__django-12308`, `django__django-12858`, `django__django-13128`, `django__django-13363`, `django__django-13568`, `django__django-13810`.

| Instance | `baseline` | `framed` | `framed-minimal` | `off-fresh` | `off` | `on` |
| --- | --- | --- | --- | --- | --- | --- |
| `astropy__astropy-12907` | resolved, 12 steps, $0.005287 | resolved, 50 steps, $0.020327 | resolved, 47 steps, $0.020149 | unresolved, 50 steps, $0.015230 | resolved, 50 steps, $0.014930 | unresolved, 37 steps, $0.013469 |
| `astropy__astropy-14365` | resolved, 14 steps, $0.005473 | unresolved, 50 steps, $0.015473 | unresolved, 50 steps, $0.013406 | unresolved, 50 steps, $0.015185 | unresolved, 50 steps, $0.015756 | unresolved, 33 steps, $0.008933 |
| `astropy__astropy-8707` | resolved, 28 steps, $0.011763 | unresolved, 50 steps, $0.016669 | unresolved, 50 steps, $0.022075 | resolved, 50 steps, $0.017498 | resolved, 50 steps, $0.018126 | unresolved, 50 steps, $0.017895 |
| `django__django-14034` | resolved, 31 steps, $0.017625 | unresolved, 50 steps, $0.015600 | unresolved, 50 steps, $0.024274 | unresolved, 50 steps, $0.015603 | unresolved, 50 steps, $0.015359 | unresolved, 50 steps, $0.015584 |
| `django__django-14349` | resolved, 10 steps, $0.005590 | resolved, 14 steps, $0.005441 | resolved, 17 steps, $0.009173 | resolved, 42 steps, $0.015186 | unresolved, 50 steps, $0.019277 | unresolved, 37 steps, $0.015170 |
| `django__django-14559` | resolved, 8 steps, $0.003828 | resolved, 14 steps, $0.004224 | resolved, 36 steps, $0.008023 | resolved, 39 steps, $0.009507 | unresolved, 50 steps, $0.013988 | unresolved, 19 steps, $0.006506 |
| `django__django-14792` | resolved, 19 steps, $0.015096 | resolved, 50 steps, $0.024952 | unresolved, 50 steps, $0.026361 | unresolved, 50 steps, $0.023482 | unresolved, 50 steps, $0.024099 | unresolved, 50 steps, $0.021404 |
| `django__django-15128` | resolved, 22 steps, $0.012903 | unresolved, 50 steps, $0.016762 | unresolved, 50 steps, $0.027840 | unresolved, 50 steps, $0.016227 | unresolved, 50 steps, $0.017067 | unresolved, 50 steps, $0.015761 |
| `django__django-15380` | resolved, 13 steps, $0.005148 | unresolved, 50 steps, $0.020758 | resolved, 37 steps, $0.008713 | unresolved, 50 steps, $0.016140 | resolved, 50 steps, $0.020602 | resolved, 41 steps, $0.012672 |
| `django__django-15572` | resolved, 11 steps, $0.004712 | resolved, 20 steps, $0.008290 | resolved, 18 steps, $0.005722 | resolved, 27 steps, $0.008082 | resolved, 16 steps, $0.004568 | resolved, 11 steps, $0.003661 |
| `django__django-15930` | resolved, 24 steps, $0.011860 | unresolved, 50 steps, $0.015699 | unresolved, 50 steps, $0.018245 | unresolved, 50 steps, $0.018836 | unresolved, 50 steps, $0.016689 | unresolved, 21 steps, $0.008333 |
| `django__django-16145` | resolved, 25 steps, $0.007932 | resolved, 34 steps, $0.010809 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.025896 | unresolved, 50 steps, $0.020546 | unresolved, 50 steps, $0.023052 |
| `django__django-16502` | resolved, 27 steps, $0.012740 | unresolved, 50 steps, $0.016968 | unresolved, 50 steps, $0.018250 | unresolved, 50 steps, $0.022290 | unresolved, 50 steps, $0.016776 | unresolved, 32 steps, $0.012180 |
| `django__django-16667` | unresolved, 8 steps, $0.002421 | resolved, 28 steps, $0.007808 | unresolved, 16 steps, $0.005876 | unresolved, 24 steps, $0.005489 | resolved, 46 steps, $0.011969 | unresolved, 16 steps, $0.003773 |
| `django__django-17087` | resolved, 11 steps, $0.004765 | unresolved, 23 steps, $0.005313 | resolved, 19 steps, $0.005246 | resolved, 50 steps, $0.015923 | resolved, 50 steps, $0.014525 | resolved, 19 steps, $0.005064 |
| `matplotlib__matplotlib-22719` | unresolved, 0 steps, unknown | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 |

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | n/a | n/a | 16 | 14 | 263 | $0.127143 + 1 unpriced | unknown | n/a | 1398.0 | 0 / 0 | 0 | 0 | fifty-instance-baseline-3 |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 16 | 7 | 583 | $0.205091 | $0.029299 | 0 | 1749.0 + 1 unknown | 4957291 / 134867 | 9 | 0 | framed-arms-1094 |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 16 | 6 | 590 | $0.233144 | $0.038857 | 0 | 1990.0 + 1 unknown | 4560830 / 172231 | 8 | 0 | framed-arms-1094 |
| `off-fresh` | lunate | none | all tools | 16 | 5 | 682 | $0.240574 | $0.048115 | 0 | 2487.0 + 1 unknown | 5715596 / 157654 | 11 | 0 | framed-arms-1094 |
| `off` | lunate | none | all tools | 16 | 6 | 712 | $0.244278 | $0.040713 | 0 | 1773.0 + 1 unknown | 6102937 / 154266 | 13 | 0 | fifty-instance-off-baseline |
| `on` | lunate | none | all tools | 16 | 3 | 516 | $0.183458 | $0.061153 | 0 | 1693.0 + 1 unknown | 4187129 / 117932 | 5 | 0 | fifty-instance-on-2 |

The baseline is mini-swe-agent: it records no `semantic_search` calls (the column reads `n/a`) and no token usage (0 / 0 means not recorded). One matplotlib row is unpriced, so its arm spend is the priced sum plus that row.

## The 15 collector-affected instances

#1105's rerun of the 15 instances the pre-fix collector lost, cap $1.00, `capReached: false`.
Every pre-fix row carries `patch collector failed (exit 1): SyntaxError: future feature
annotations is not defined`; after the fix every row has `collectorExitCode: 0`, the three arms
record 10, 12 and 8 patches and resolve 10, 10 and 8 of 15. The remaining failures are the
agent's own exits. Its limit-hit counts are the same `steps == 50` rule: 3, 4 and 12 after
the fix, 6, 2 and 9 before it; the card's 2026-12-08 block recorded 0 from the per-row `limit`
field the 2026-12-09 Decision replaces.

| Instance | `framed` | `framed-minimal` | `off-fresh` | `framed-before-fix` | `framed-minimal-before-fix` | `off-fresh-before-fix` |
| --- | --- | --- | --- | --- | --- | --- |
| `django__django-11095` | resolved, 44 steps, $0.011785 | resolved, 12 steps, $0.002746 | resolved, 50 steps, $0.014121 | unresolved, 13 steps, $0.003584 | unresolved, 27 steps, $0.006490 | unresolved, 50 steps, $0.012785 |
| `django__django-11211` | unresolved, 18 steps, $0.007144 | unresolved, 50 steps, $0.018379 | unresolved, 50 steps, $0.025110 | unresolved, 50 steps, $0.014215 | unresolved, 50 steps, $0.018248 | unresolved, 50 steps, $0.021226 |
| `django__django-11477` | unresolved, 50 steps, $0.018893 | unresolved, 34 steps, $0.014479 | unresolved, 50 steps, $0.017973 | unresolved, 50 steps, $0.022589 | unresolved, 16 steps, $0.006507 | unresolved, 50 steps, $0.019792 |
| `django__django-11790` | unresolved, 20 steps, $0.007338 | unresolved, 19 steps, $0.007602 | unresolved, 25 steps, $0.006179 | unresolved, 27 steps, $0.009269 | unresolved, 19 steps, $0.005495 | unresolved, 50 steps, $0.013166 |
| `django__django-12050` | resolved, 14 steps, $0.005046 | resolved, 12 steps, $0.002688 | resolved, 33 steps, $0.009207 | unresolved, 50 steps, $0.018786 | unresolved, 17 steps, $0.006622 | unresolved, 50 steps, $0.020183 |
| `django__django-12308` | unresolved, 50 steps, $0.028295 | unresolved, 50 steps, $0.028283 | unresolved, 50 steps, $0.019787 | unresolved, 50 steps, $0.021610 | unresolved, 50 steps, $0.019798 | unresolved, 50 steps, $0.019870 |
| `django__django-12858` | resolved, 31 steps, $0.021544 | resolved, 45 steps, $0.025599 | unresolved, 50 steps, $0.016667 | unresolved, 50 steps, $0.013131 | unresolved, 26 steps, $0.008453 | unresolved, 23 steps, $0.007999 |
| `django__django-13128` | unresolved, 50 steps, $0.021147 | unresolved, 50 steps, $0.029454 | unresolved, 50 steps, $0.032932 | unresolved, 19 steps, $0.004281 | unresolved, 15 steps, $0.003542 | unresolved, 50 steps, $0.019444 |
| `django__django-13363` | resolved, 38 steps, $0.010793 | resolved, 38 steps, $0.009910 | resolved, 50 steps, $0.017781 | unresolved, 17 steps, $0.005300 | unresolved, 41 steps, $0.011246 | unresolved, 50 steps, $0.014808 |
| `django__django-13568` | resolved, 38 steps, $0.013506 | resolved, 49 steps, $0.015368 | unresolved, 50 steps, $0.014449 | unresolved, 29 steps, $0.008890 | unresolved, 26 steps, $0.006162 | unresolved, 35 steps, $0.011857 |
| `django__django-13810` | resolved, 18 steps, $0.010677 | resolved, 22 steps, $0.010861 | resolved, 50 steps, $0.030621 | unresolved, 18 steps, $0.004656 | unresolved, 37 steps, $0.010417 | unresolved, 50 steps, $0.018324 |
| `scikit-learn__scikit-learn-10844` | resolved, 11 steps, $0.002145 | resolved, 34 steps, $0.021813 | resolved, 50 steps, $0.020685 | unresolved, 8 steps, $0.002954 | unresolved, 26 steps, $0.009148 | unresolved, 38 steps, $0.012066 |
| `scikit-learn__scikit-learn-13328` | resolved, 12 steps, $0.003542 | resolved, 22 steps, $0.005749 | resolved, 27 steps, $0.007135 | unresolved, 15 steps, $0.004408 | unresolved, 22 steps, $0.006411 | unresolved, 27 steps, $0.007416 |
| `scikit-learn__scikit-learn-14894` | resolved, 21 steps, $0.008621 | resolved, 27 steps, $0.014058 | resolved, 50 steps, $0.018766 | unresolved, 13 steps, $0.005644 | unresolved, 43 steps, $0.015086 | unresolved, 23 steps, $0.008756 |
| `scikit-learn__scikit-learn-9288` | resolved, 16 steps, $0.009120 | resolved, 50 steps, $0.016560 | resolved, 50 steps, $0.020928 | unresolved, 50 steps, $0.021033 | unresolved, 8 steps, $0.003671 | unresolved, 23 steps, $0.010501 |

| Arm | Tool | Framing | Tools | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `framed` | lunate | framings/swebench-task-template.md | all tools | 15 | 10 | 431 | $0.179596 | $0.017960 | 0 | 2466.0 | 3168858 / 116029 | 3 | 0 | framed-arms-1094-affected |
| `framed-minimal` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 15 | 10 | 514 | $0.223547 | $0.022355 | 0 | 2789.0 | 3325757 / 179409 | 4 | 0 | framed-arms-1094-affected |
| `off-fresh` | lunate | none | all tools | 15 | 8 | 685 | $0.272342 | $0.034043 | 0 | 3133.0 | 5533570 / 171435 | 12 | 0 | framed-arms-1094-affected |
| `framed-before-fix` | lunate | framings/swebench-task-template.md | all tools | 15 | 0 | 459 | $0.160350 | unknown | 0 | 1688.0 | 3485706 / 123751 | 6 | 15 | framed-arms-1094 |
| `framed-minimal-before-fix` | lunate | framings/swebench-task-template.md | read, write, edit, bash | 15 | 0 | 423 | $0.137296 | unknown | 0 | 1462.0 | 2408953 / 118971 | 2 | 15 | framed-arms-1094 |
| `off-fresh-before-fix` | lunate | none | all tools | 15 | 0 | 619 | $0.218192 | unknown | 0 | 2443.0 | 4915013 / 156484 | 9 | 15 | framed-arms-1094 |

## The keep/remove reading

The binding Decision of 2026-12-08 is that `semantic_search` stays an opt-in tool, off by
default. It was called 0 times in 50 by both SWE-bench arms (every committed row of the off and
on runs records 0), so it is not what moves those numbers; on the doc-search prose eval its hint
beat a plain grep hint by 2 of 25 questions (17 vs 15) at slightly lower cost, which is a hint
effect, not a reason to switch a default.

## What is not retained

The off, on and baseline runs' per-instance rows are committed (`summary.json` in each run
directory), and the off and on runs also commit their per-instance `predictions.jsonl` and, for
a scored instance, `report.json`. What is not retained:

- **The baseline's per-instance predictions and official reports.** The committed tree holds only the
  matplotlib instance's empty prediction line (`baseline/predictions.jsonl`) and
  `django__django-17087`'s report (`baseline/report.json`). The other 26 instances' predictions and
  reports were not retained, so all 27 rows point their `workDir` at that one artifact directory.
  They are not reconstructed.
- **The three never-started matplotlib slots of the off and on runs.** The image would not unpack
  on the host; there is no prediction in the committed tree, each slot carries a
  `pull-failure.txt` note matching the framed arms' nine, and the row records `exit 1`.
- **The trajectories and the rest of the run hosts' working trees** for every run here; the
  per-instance predictions and official reports under each `workDir` are the committed evidence.

## Sources

- `eval/swebench/runs/framed-arms-1094/summary.json` — the three framed arms' 150 rows.
- `eval/swebench/runs/framed-arms-1094-affected/summary.json` — the 15-instance rerun's 45 rows.
- `eval/swebench/runs/fifty-instance-off-baseline/summary.json` — the off arm's 50 rows.
- `eval/swebench/runs/fifty-instance-on-2/summary.json` — the on arm's 50 rows.
- `eval/swebench/runs/fifty-instance-baseline-3/summary.json` — the baseline's 27 rows.
- issue #1066, Decisions of 2026-12-08 and 2026-12-09 — the keep/remove reading, the combined
  headline and the `steps == 50` limit-hit rule.
- issue #1066, Acceptance — the card's baseline count of 18 resolved; the committed baseline rows
  record 24/27, the count the Decision of 2026-12-08 carries. Both records stay labelled.
