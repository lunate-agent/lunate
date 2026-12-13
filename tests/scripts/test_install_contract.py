"""Pins the one default releases base the two installers and the distribution spec name (#1165).

`install.sh` and `install.ps1` compose their download URLs from a releases base, and
`LUNATE_INSTALL_BASE_URL` overrides it. The base a plain `sh install.sh` or `irm | iex` call falls back to
is therefore a user-facing contract, and the distribution spec states it. The gate's install roundtrip
always supplies the base as a local fixture, so it proves the seam and never the default: nothing compared
the checked-in default with the documented one, and the spec kept naming `wdaniel1993/lunate` after `#733`
moved the project, the tap and the bucket to the `lunate-agent` organisation and repointed every live
reference. These tests read the three files as text — no build, no network, no PowerShell — the way the
gate's other script checks do.
"""

import re
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
INSTALL_SH = REPOSITORY_ROOT / "install.sh"
INSTALL_PS1 = REPOSITORY_ROOT / "install.ps1"
SPEC = REPOSITORY_ROOT / "openspec" / "specs" / "distribution" / "spec.md"

CANONICAL = "https://github.com/lunate-agent/lunate/releases"

# Any release base a live document names, whichever repository it points at.
RELEASE_BASE = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/releases")


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def sh_default_base(text: str) -> str:
    """The base `install.sh` falls back to when `LUNATE_INSTALL_BASE_URL` is unset."""
    match = re.search(r'^base="\$\{LUNATE_INSTALL_BASE_URL:-([^}"]*)\}"$', text, re.MULTILINE)
    if not match:
        raise AssertionError(
            'install.sh no longer assigns base="${LUNATE_INSTALL_BASE_URL:-<default>}"; '
            "the install-contract check cannot read the default releases base"
        )
    return match.group(1)


def ps_default_base(text: str) -> str:
    """The base `install.ps1` falls back to when `LUNATE_INSTALL_BASE_URL` is unset."""
    match = re.search(r"^\s*\$baseUrl = '([^']+)'\s*$", text, re.MULTILINE)
    if not match:
        raise AssertionError(
            "install.ps1 no longer falls back to a literal $baseUrl when the environment is unset; "
            "the install-contract check cannot read the default releases base"
        )
    return match.group(1)


def requirement(text: str, name: str) -> str:
    """One `### Requirement:` block of the living spec, scenarios included."""
    start = re.search(rf"^### Requirement: {re.escape(name)}$", text, re.MULTILINE)
    if not start:
        raise AssertionError(f"the distribution spec has no requirement named {name!r}")
    rest = text[start.end() :]
    end = re.search(r"^#{2,3} ", rest, re.MULTILINE)
    return rest[: end.start()] if end else rest


class InstallContractTests(unittest.TestCase):
    def test_install_sh_defaults_to_the_canonical_release_base(self) -> None:
        self.assertEqual(CANONICAL, sh_default_base(text_of(INSTALL_SH)))

    def test_install_ps1_defaults_to_the_canonical_release_base(self) -> None:
        self.assertEqual(CANONICAL, ps_default_base(text_of(INSTALL_PS1)))

    def test_neither_installer_names_another_release_base(self) -> None:
        for path in (INSTALL_SH, INSTALL_PS1):
            found = {url for url in RELEASE_BASE.findall(text_of(path))}
            self.assertEqual(
                {CANONICAL},
                found,
                f"{path.name} names {sorted(found)}; the canonical release base is {CANONICAL}",
            )

    def test_both_installers_compose_the_release_paths_from_that_base(self) -> None:
        sh = text_of(INSTALL_SH)
        self.assertIn('root="${base}/download/${tag}"', sh)
        self.assertIn('root="${base}/latest/download"', sh)

        ps1 = text_of(INSTALL_PS1)
        self.assertIn('$rootUrl = "$baseUrl/download/$tag"', ps1)
        self.assertIn('$rootUrl = "$baseUrl/latest/download"', ps1)

    def test_the_environment_override_still_wins(self) -> None:
        # The `:-` expansion is what makes the override win in sh; the PowerShell script reads the
        # environment variable before it falls back to the literal.
        self.assertIn("${LUNATE_INSTALL_BASE_URL:-", text_of(INSTALL_SH))
        self.assertIn("$baseUrl = $env:LUNATE_INSTALL_BASE_URL", text_of(INSTALL_PS1))

    def test_the_spec_names_the_same_base_as_the_installers_default(self) -> None:
        spec = text_of(SPEC)
        for name in ("Install script (sh)", "Install script (PowerShell)"):
            block = requirement(spec, name)
            bases = sorted({url for url in RELEASE_BASE.findall(block)})
            self.assertEqual(
                [CANONICAL],
                bases,
                f"the {name!r} requirement names {bases}; the installers default to {CANONICAL}",
            )
            self.assertIn("LUNATE_INSTALL_BASE_URL", block)

    def test_the_spec_calls_that_base_the_default(self) -> None:
        block = requirement(text_of(SPEC), "Install script (sh)")
        self.assertRegex(
            block,
            re.escape(CANONICAL) + r"[^.]{0,120}?by default",
            f"the sh requirement does not call {CANONICAL} the default releases base",
        )


if __name__ == "__main__":
    unittest.main()
