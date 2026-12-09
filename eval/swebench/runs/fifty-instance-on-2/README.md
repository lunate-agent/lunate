# Run evidence — fifty-instance-on-2

The `semantic-search-on` arm of #860's 50-instance sample, rerun after the adapter forwarded the prepared home's own
credentials (PR #1055). The per-instance evidence is committed here —
`lunate/semantic-search-on-<instance>/predictions.jsonl` and, where the instance was scored, `report.json` — and the
run's own rows are `summary.json`. The run had a $2.40 cap that was not reached (reported spend
$0.718890).

Committed rows: 50 attempted, 7 resolved,
1873 steps, $0.7189,
27 limit hits (steps at the 50-step ceiling),
0 rows lost to the collector defect. Three
instances have no prediction (the matplotlib images would not unpack on the host, `lchown … invalid
argument`), and count as unresolved; each of those three slots carries a `pull-failure.txt` note and
no empty prediction, matching the framed arms' nine never-started slots.

The views this arm is read in (the combined headline, all 50, the baseline's 27 and the clean 16)
are in [`../framed-arms-1094/views.md`](../framed-arms-1094/views.md). Its aggregates are recomputed
there from these rows, not copied from the card.
