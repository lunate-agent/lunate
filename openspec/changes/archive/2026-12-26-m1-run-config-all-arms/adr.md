## Context

This change stays inside the SWE-bench eval harness. It adds a committed run definition and
extends its existing configuration surface (prompt class home and shared arm limits) without
changing the product loop, tool contracts, protocols or package dependencies.

## Decision

No new ADR is required. The prepared-home pattern for a product setting already follows ADR-0048
and the doc-search class arm; the harness continues to treat definitions as data.

## Consequences

No architecture decision needs maintainer sign-off. The change remains an eval harness and
committed-config change, documented in `eval/README.md`.
