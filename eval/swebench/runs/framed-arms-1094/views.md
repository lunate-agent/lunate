# #1094 framed arms — the overlap views

This file composes the committed per-instance evidence of
[`framed-arms-1094`](summary.json) and
[`framed-arms-1094-affected`](../framed-arms-1094-affected/summary.json) into the views
the card's dated Decision of 2026-12-08 reads. The framed arms' rows are computed from those
two committed summaries; the baseline, off and on aggregates are the card's binding Decision,
because their per-instance records are not retained in the repository. Machine-readable rows
and the same aggregates are in [`views.json`](views.json).

The `all-50`, `baseline-27` and `clean-16` views are the main run; the `affected-15` view is
#1105's rerun after the Python 3.6 collector fix, beside the same 15 instances before the fix.

## All 50 instances

Each Lunate arm ran all 50; the baseline ran 27 of them, so its row is never padded to 50.
Nine arm-instances (the three matplotlib images) never started because the image would not
unpack on the host (`lchown … invalid argument`); they have no prediction and count as
unresolved.

| Arm | Tool | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `framed` | lunate | 50 | 12 | 1880 | $0.679867 | $0.056656 | 0 | 6651.0 + 3 unknown | 16394591 / 460137 | 0 | 15 | framed-arms-1094 |
| `framed-minimal` | lunate | 50 | 10 | 1827 | $0.692404 | $0.069240 | 0 | 6901.0 + 3 unknown | 13392713 / 532925 | 0 | 15 | framed-arms-1094 |
| `off-fresh` | lunate | 50 | 8 | 2132 | $0.786775 | $0.098347 | 0 | 7914.0 + 3 unknown | 18027792 / 546281 | 0 | 15 | framed-arms-1094 |
| `off` | lunate | 50 | 9 | unknown | $0.796574 | $0.088508 | 0 | unknown | unknown | unknown | unknown | issue #1066 Decisions, 2026-12-08 |
| `on` | lunate | 50 | 7 | unknown | $0.718890 | $0.102699 | 0 | unknown | unknown | unknown | unknown | issue #1066 Decisions, 2026-12-08 |
| `baseline` | mini-swe-agent | 27 | 24 (issue #1066 Decisions, 2026-12-08) / 18 (issue #1066 Acceptance) | 471 | unknown | unknown | 0 | unknown | unknown | unknown | unknown | issue #1066 Decisions, 2026-12-08 |

The off and on rows are the `semantic-search-off` (`fifty-instance-off-baseline`) and
`semantic-search-on` (`fifty-instance-on-2`) arms; their full-50 steps are not in the records,
only their resolved counts and spend. The baseline is `fifty-instance-baseline-3`. Its card
Acceptance records 18 resolved while the binding Decision's 27-instance view records 24/27;
both are shown rather than one being chosen without the per-instance reports.

## The 27 instances the baseline attempted

The first 27 of the pinned subset. The baseline, off and on per-instance verdicts are not
retained, so this table carries the committed framed rows beside the aggregate for the other
three arms.

| Instance | `framed` | `framed-minimal` | `off-fresh` |
| --- | --- | --- | --- |
| `astropy__astropy-12907` | resolved, 50 steps, $0.020327 | resolved, 47 steps, $0.020149 | unresolved, 50 steps, $0.015230 |
| `astropy__astropy-14365` | unresolved, 50 steps, $0.015473 | unresolved, 50 steps, $0.013406 | unresolved, 50 steps, $0.015185 |
| `astropy__astropy-8707` | unresolved, 50 steps, $0.016669 | unresolved, 50 steps, $0.022075 | resolved, 50 steps, $0.017498 |
| `django__django-11095` | unresolved, 13 steps, $0.003584 | unresolved, 27 steps, $0.006490 | unresolved, 50 steps, $0.012785 |
| `django__django-11211` | unresolved, 50 steps, $0.014215 | unresolved, 50 steps, $0.018248 | unresolved, 50 steps, $0.021226 |
| `django__django-11477` | unresolved, 50 steps, $0.022589 | unresolved, 16 steps, $0.006507 | unresolved, 50 steps, $0.019792 |
| `django__django-11790` | unresolved, 27 steps, $0.009269 | unresolved, 19 steps, $0.005495 | unresolved, 50 steps, $0.013166 |
| `django__django-12050` | unresolved, 50 steps, $0.018786 | unresolved, 17 steps, $0.006622 | unresolved, 50 steps, $0.020183 |
| `django__django-12308` | unresolved, 50 steps, $0.021610 | unresolved, 50 steps, $0.019798 | unresolved, 50 steps, $0.019870 |
| `django__django-12858` | unresolved, 50 steps, $0.013131 | unresolved, 26 steps, $0.008453 | unresolved, 23 steps, $0.007999 |
| `django__django-13128` | unresolved, 19 steps, $0.004281 | unresolved, 15 steps, $0.003542 | unresolved, 50 steps, $0.019444 |
| `django__django-13363` | unresolved, 17 steps, $0.005300 | unresolved, 41 steps, $0.011246 | unresolved, 50 steps, $0.014808 |
| `django__django-13568` | unresolved, 29 steps, $0.008890 | unresolved, 26 steps, $0.006162 | unresolved, 35 steps, $0.011857 |
| `django__django-13810` | unresolved, 18 steps, $0.004656 | unresolved, 37 steps, $0.010417 | unresolved, 50 steps, $0.018324 |
| `django__django-14034` | unresolved, 50 steps, $0.015600 | unresolved, 50 steps, $0.024274 | unresolved, 50 steps, $0.015603 |
| `django__django-14349` | resolved, 14 steps, $0.005441 | resolved, 17 steps, $0.009173 | resolved, 42 steps, $0.015186 |
| `django__django-14559` | resolved, 14 steps, $0.004224 | resolved, 36 steps, $0.008023 | resolved, 39 steps, $0.009507 |
| `django__django-14792` | resolved, 50 steps, $0.024952 | unresolved, 50 steps, $0.026361 | unresolved, 50 steps, $0.023482 |
| `django__django-15128` | unresolved, 50 steps, $0.016762 | unresolved, 50 steps, $0.027840 | unresolved, 50 steps, $0.016227 |
| `django__django-15380` | unresolved, 50 steps, $0.020758 | resolved, 37 steps, $0.008713 | unresolved, 50 steps, $0.016140 |
| `django__django-15572` | resolved, 20 steps, $0.008290 | resolved, 18 steps, $0.005722 | resolved, 27 steps, $0.008082 |
| `django__django-15930` | unresolved, 50 steps, $0.015699 | unresolved, 50 steps, $0.018245 | unresolved, 50 steps, $0.018836 |
| `django__django-16145` | resolved, 34 steps, $0.010809 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.025896 |
| `django__django-16502` | unresolved, 50 steps, $0.016968 | unresolved, 50 steps, $0.018250 | unresolved, 50 steps, $0.022290 |
| `django__django-16667` | resolved, 28 steps, $0.007808 | unresolved, 16 steps, $0.005876 | unresolved, 24 steps, $0.005489 |
| `django__django-17087` | unresolved, 23 steps, $0.005313 | resolved, 19 steps, $0.005246 | resolved, 50 steps, $0.015923 |
| `matplotlib__matplotlib-22719` | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 |

| Arm | Tool | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | 27 | 24 (issue #1066 Decisions, 2026-12-08) / 18 (issue #1066 Acceptance) | 471 | unknown | unknown | 0 | unknown | unknown | unknown | unknown | issue #1066 Decisions, 2026-12-08 |
| `framed` | lunate | 27 | 7 | 956 | $0.331402 | $0.047343 | 0 | 2990.0 + 1 unknown | 7748474 / 228784 | 0 | 11 | framed-arms-1094 |
| `framed-minimal` | lunate | 27 | 6 | 914 | $0.336124 | $0.056021 | 0 | 3005.0 + 1 unknown | 6368715 / 260091 | 0 | 11 | framed-arms-1094 |
| `off-fresh` | lunate | 27 | 5 | 1190 | $0.420028 | $0.084006 | 0 | 4519.0 + 1 unknown | 9817113 / 283666 | 0 | 11 | framed-arms-1094 |
| `off` | lunate | 27 | 6 | 1208 | $0.421200 | $0.070200 | 0 | unknown | unknown | 0 | 0 | issue #1066 Decisions, 2026-12-08 |
| `on` | lunate | 27 | 3 | 888 | $0.316200 | $0.105400 | 0 | unknown | unknown | 0 | 0 | issue #1066 Decisions, 2026-12-08 |

## The clean 16

The 16 of those 27 that no Lunate arm lost to the collector defect. Excluded: `django__django-11095`, `django__django-11211`, `django__django-11477`, `django__django-11790`, `django__django-12050`, `django__django-12308`, `django__django-12858`, `django__django-13128`, `django__django-13363`, `django__django-13568`, `django__django-13810`.

| Instance | `framed` | `framed-minimal` | `off-fresh` |
| --- | --- | --- | --- |
| `astropy__astropy-12907` | resolved, 50 steps, $0.020327 | resolved, 47 steps, $0.020149 | unresolved, 50 steps, $0.015230 |
| `astropy__astropy-14365` | unresolved, 50 steps, $0.015473 | unresolved, 50 steps, $0.013406 | unresolved, 50 steps, $0.015185 |
| `astropy__astropy-8707` | unresolved, 50 steps, $0.016669 | unresolved, 50 steps, $0.022075 | resolved, 50 steps, $0.017498 |
| `django__django-14034` | unresolved, 50 steps, $0.015600 | unresolved, 50 steps, $0.024274 | unresolved, 50 steps, $0.015603 |
| `django__django-14349` | resolved, 14 steps, $0.005441 | resolved, 17 steps, $0.009173 | resolved, 42 steps, $0.015186 |
| `django__django-14559` | resolved, 14 steps, $0.004224 | resolved, 36 steps, $0.008023 | resolved, 39 steps, $0.009507 |
| `django__django-14792` | resolved, 50 steps, $0.024952 | unresolved, 50 steps, $0.026361 | unresolved, 50 steps, $0.023482 |
| `django__django-15128` | unresolved, 50 steps, $0.016762 | unresolved, 50 steps, $0.027840 | unresolved, 50 steps, $0.016227 |
| `django__django-15380` | unresolved, 50 steps, $0.020758 | resolved, 37 steps, $0.008713 | unresolved, 50 steps, $0.016140 |
| `django__django-15572` | resolved, 20 steps, $0.008290 | resolved, 18 steps, $0.005722 | resolved, 27 steps, $0.008082 |
| `django__django-15930` | unresolved, 50 steps, $0.015699 | unresolved, 50 steps, $0.018245 | unresolved, 50 steps, $0.018836 |
| `django__django-16145` | resolved, 34 steps, $0.010809 | unresolved, 50 steps, $0.019792 | unresolved, 50 steps, $0.025896 |
| `django__django-16502` | unresolved, 50 steps, $0.016968 | unresolved, 50 steps, $0.018250 | unresolved, 50 steps, $0.022290 |
| `django__django-16667` | resolved, 28 steps, $0.007808 | unresolved, 16 steps, $0.005876 | unresolved, 24 steps, $0.005489 |
| `django__django-17087` | unresolved, 23 steps, $0.005313 | resolved, 19 steps, $0.005246 | resolved, 50 steps, $0.015923 |
| `matplotlib__matplotlib-22719` | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 | unresolved, 0 steps, $0.000000 |

| Arm | Tool | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `baseline` | mini-swe-agent | 16 | 14 (issue #1066 Decisions, 2026-12-08) | 263 | unknown | unknown | 0 | unknown | unknown | unknown | unknown | issue #1066 Decisions, 2026-12-08 |
| `framed` | lunate | 16 | 7 | 583 | $0.205091 | $0.029299 | 0 | 1749.0 + 1 unknown | 4957291 / 134867 | 0 | 0 | framed-arms-1094 |
| `framed-minimal` | lunate | 16 | 6 | 590 | $0.233144 | $0.038857 | 0 | 1990.0 + 1 unknown | 4560830 / 172231 | 0 | 0 | framed-arms-1094 |
| `off-fresh` | lunate | 16 | 5 | 682 | $0.240574 | $0.048115 | 0 | 2487.0 + 1 unknown | 5715596 / 157654 | 0 | 0 | framed-arms-1094 |
| `off` | lunate | 16 | 6 | 712 | $0.244300 | $0.040717 | 0 | unknown | unknown | 0 | 0 | issue #1066 Decisions, 2026-12-08 |
| `on` | lunate | 16 | 3 | 516 | $0.183500 | $0.061167 | 0 | unknown | unknown | 0 | 0 | issue #1066 Decisions, 2026-12-08 |

## The 15 collector-affected instances

#1105's rerun of the 15 instances the pre-fix collector lost, cap $1.00, `capReached: false`.
Every pre-fix row carries `patch collector failed (exit 1): SyntaxError: future feature
annotations is not defined`; after the fix every row has `collectorExitCode: 0`, the three arms
record 10, 12 and 8 patches and resolve 10, 10 and 8 of 15. The remaining failures are the
agent's own exits.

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

| Arm | Tool | Attempted | Resolved | Steps | Spend | $/resolved | Search calls | Wall time (s) | In / out tokens | Limit hits | Collector-lost | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `framed` | lunate | 15 | 10 | 431 | $0.179596 | $0.017960 | 0 | 2466.0 | 3168858 / 116029 | 0 | 0 | framed-arms-1094-affected |
| `framed-minimal` | lunate | 15 | 10 | 514 | $0.223547 | $0.022355 | 0 | 2789.0 | 3325757 / 179409 | 0 | 0 | framed-arms-1094-affected |
| `off-fresh` | lunate | 15 | 8 | 685 | $0.272342 | $0.034043 | 0 | 3133.0 | 5533570 / 171435 | 0 | 0 | framed-arms-1094-affected |
| `framed-before-fix` | lunate | 15 | 0 | 459 | $0.160350 | unknown | 0 | 1688.0 | 3485706 / 123751 | 0 | 15 | framed-arms-1094 |
| `framed-minimal-before-fix` | lunate | 15 | 0 | 423 | $0.137296 | unknown | 0 | 1462.0 | 2408953 / 118971 | 0 | 15 | framed-arms-1094 |
| `off-fresh-before-fix` | lunate | 15 | 0 | 619 | $0.218192 | unknown | 0 | 2443.0 | 4915013 / 156484 | 0 | 15 | framed-arms-1094 |

## The keep/remove reading

The binding Decision of 2026-12-08 is that `semantic_search` stays an opt-in tool, off by
default. It was called 0 times in 50 by both SWE-bench arms, so it is not what moves those
numbers; on the doc-search prose eval its hint beat a plain grep hint by 2 of 25 questions
(17 vs 15) at slightly lower cost, which is a hint effect, not a reason to switch a default.

## What is not retained

- The per-instance rows of `fifty-instance-off-baseline`, `fifty-instance-on-2` and
  `fifty-instance-baseline-3`: predictions, official reports, steps, tokens, spend and wall
  time. Only their aggregates above survive in the card's Decision. They are not reconstructed.
- The full-50 steps of the off and on arms, the baseline's spend and every arm's input/output
  tokens and wall time in those three runs.
- Trajectories and the rest of the run host's working tree for both committed runs; the
  per-instance predictions and official reports under each `workDir` are the committed evidence.

## Sources

- `eval/swebench/runs/framed-arms-1094/summary.json` — the three framed arms' 150 rows.
- `eval/swebench/runs/framed-arms-1094-affected/summary.json` — the 15-instance rerun's 45 rows.
- issue #1066, Decisions of 2026-12-08 — the aggregate views and the keep/remove reading.
- issue #1066, Acceptance — the card's baseline counts, including the 18-resolved record.
