# Run evidence — framed-arms-1094-affected

This directory holds #1105's rerun of the 15 instances the pre-fix patch collector lost, after the
collector was made to run on Python 3.6. The cap was $1.00 and was not reached (`capReached:
false`, reported spend $0.675485). [`summary.json`](summary.json) is the orchestrator's own summary,
[`summary.md`](summary.md) its rendered form.

The 15 instances are the 11 `django__django-*` instances the main run lost to the collector defect
inside the baseline's 27, plus the four `scikit-learn__scikit-learn-*` instances it lost outside
that view. Every row has `collectorExitCode: 0`; the three arms record 10, 12 and 8 patches and
resolve 10, 10 and 8 of 15. The same 15 instances before the fix, from
[`../framed-arms-1094/summary.json`](../framed-arms-1094/summary.json), are in
[`../framed-arms-1094/views.md`](../framed-arms-1094/views.md): 0/15 in every arm, each row a
`patch collector failed (exit 1): SyntaxError: future feature annotations is not defined`.

Trajectories and the rest of the run host's working tree are not retained; the per-instance
predictions and official reports under each `workDir` are the committed evidence.
