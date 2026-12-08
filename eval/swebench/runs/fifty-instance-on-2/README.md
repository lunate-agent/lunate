# Run evidence — fifty-instance-on-2

This is the `semantic-search-on` arm of #860's first 50-instance sample
(`fifty-instance-on-2`), rerun after the adapter forwarded the prepared home's own credentials
(PR #1055). Its per-instance predictions, official reports and working tree stayed on the run host
(the Strix Halo box) and were not committed, so this directory names the missing evidence instead
of reconstructing it.

The records that survive are the aggregates in #1066's dated Decision of 2026-12-08:

| View | Instances | Resolved | Steps | Spend | `semantic_search` calls | Limit hits | Collector-lost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| All 50 | 50 attempted | 7 | unknown | $0.71889 | 0 | unknown | unknown |
| The baseline's 27 | 27 | 3 | 888 | $0.3162 | 0 | 0 | 0 |
| Clean 16 | 16 | 3 | 516 | $0.1835 | 0 | 0 | 0 |

The per-instance rows, input/output tokens and wall time are not retained. The committed framed
arms' rows on the same views are in
[`../framed-arms-1094/views.md`](../framed-arms-1094/views.md) and
[`../framed-arms-1094/views.json`](../framed-arms-1094/views.json).
