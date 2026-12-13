# ADR review — distribution-default-release-base

## Read

Every ADR under `adr/` in force at this change: ADR-0003 (the loop runs tools), ADR-0037 (the CI gate
is sized by event), ADR-0041 (net11.0 only) and ADR-0043/0044/0045 (contract closed sets and the decision
model's ownership). None of them constrains which repository the release base names: the installers'
download base is a distribution fact, not a loop, tool-contract, protocol or dependency decision.

## Decision

No new ADR. This change corrects one capability requirement to the base the repository already uses —
`origin` is `https://github.com/lunate-agent/lunate.git`, and `#733` repointed the installers, the channel
manifests, `scripts/published_release.py`, `scripts/docs-sync`, the README and `smoke.yml` to that
organisation, deliberately leaving the specs to a change of their own. Naming the canonical repository in
the distribution spec is therefore the completion of an executed decision, not a new durable architectural
commitment, and it changes no dependency, boundary, protocol or contract.

The winget `PackageIdentifier` `wdaniel1993.lunate` stays: a published identifier cannot change (`#733`).
