# Run evidence — fifty-instance-on-2

The `semantic-search-on` arm of #860's 50-instance sample, rerun after the adapter forwarded the prepared home's own
credentials (PR #1055). The per-instance evidence is committed here —
`lunate/semantic-search-on-<instance>/predictions.jsonl` and, where the instance was scored, `report.json` — and the
run's own rows are `summary.json`.

Committed rows: 50 attempted, 7 resolved,
1873 steps, $0.7189,
27 limit hits, 0 collector-lost. Three
instances have no prediction (the matplotlib images), and count as unresolved.
