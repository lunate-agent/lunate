## 1. The contract test comes first

- [x] 1.1 Write `tests/scripts/test_install_contract.py` (Python 3 standard library only, files read as
      text, no network, no PowerShell): the default releases base in `install.sh`, in `install.ps1` and in
      `openspec/specs/distribution/spec.md` are the same canonical URL
      `https://github.com/lunate-agent/lunate/releases`; both scripts compose `latest/download` and
      `download/<tag>` from the base they use; and both still honour `LUNATE_INSTALL_BASE_URL`. Run it and
      see the spec half fail before the delta is archived.
- [x] 1.2 Run it again after the archive — the spec, `install.sh` and `install.ps1` agree — and see it pass.

## 2. Wire it into the gate

- [x] 2.1 Add `python3 tests/scripts/test_install_contract.py` to the platform profile's packaging step in
      `scripts/verify.sh`, beside the packaging-file existence check, because the full-profile install
      roundtrip sets `LUNATE_INSTALL_BASE_URL` to a fixture and cannot see the default.
- [x] 2.2 Run the step's commands by hand: `python3 tests/scripts/test_install_contract.py`,
      `python3 tests/scripts/test_tree_checks.py`, `bash -n scripts/verify.sh`.

## 3. The installer defaults and the docs

- [x] 3.1 Confirm `install.sh` and `install.ps1` need no edit: their no-override default is already the
      canonical base, and the diff shows them byte-identical.
- [x] 3.2 Say in `docs/dev/distribution.md` that both installers default to the canonical repository's
      releases page and that `LUNATE_INSTALL_BASE_URL` overrides it, so the runbook and the spec agree.

## 4. Gate, delta and archive

- [x] 4.1 Run the fast gate: `dotnet csharpier check .`, the platform profile's changed steps, and
      `openspec validate distribution-default-release-base --strict`.
- [x] 4.2 Write `changes/<pull request number>.md` under the release's own heading, before the archive.
- [x] 4.3 Run `openspec validate --all --strict`, then `openspec archive distribution-default-release-base
      --yes` as the branch's last commit.
