"""Pins the `perf (macos-latest)` wiring the paired startup comparison depends on (#1077).

`scripts/perf.sh` compares the head with a reference only when it is handed one; without it the script
is the absolute-budget gate the pair replaced. So the job has to keep fetching the newest published
release and passing it beside the head — and the checkout has to carry the tags
`scripts/published_release.py` reads to name that release. A silently dropped argument would restore
the gate this change removes, which is exactly what these tests refuse.

The assertions read `.github/workflows/ci.yml` as text: the gate's Python has no YAML parser, and the
subject is wiring — which step fetches what, which argument reaches the script — not a parsed tree.
"""

import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml"

RELEASE_STEP = "      - name: Previous release"
STARTUP_STEP = "      - name: Startup regression (against the previous release)"


def without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def step_block(text: str, name: str) -> str:
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line == name:
            block = [line]
            for following in lines[index + 1 :]:
                if following.startswith("      - name:"):
                    break
                block.append(following)
            return "\n".join(block)
    return ""


class PerfJobWiringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workflow = without_comments(WORKFLOW.read_text(encoding="utf-8"))

    def test_the_job_fetches_the_newest_published_release(self) -> None:
        """The reference half is the release's own asset, named by the repository's one definition."""
        block = step_block(self.workflow, RELEASE_STEP)

        self.assertIn("python3 scripts/published_release.py", block)
        self.assertIn("LUNATE_INSTALL_VERSION=", block)
        self.assertIn("sh install.sh --prefix artifacts/release", block)

    def test_the_checkout_carries_the_tags_the_release_lookup_reads(self) -> None:
        """A shallow checkout has no tags, and `published_release.py` would fail before the measure."""
        self.assertIn("fetch-depth: 0", self.workflow)
        self.assertIn("fetch-tags: true", self.workflow)

    def test_the_startup_step_hands_over_both_binaries_and_the_margin(self) -> None:
        """One argument short and the leg is the absolute gate again, with nothing to say so."""
        block = step_block(self.workflow, STARTUP_STEP)

        self.assertIn('"artifacts/publish/${{ matrix.rid }}/lunate"', block)
        self.assertIn('"artifacts/release/lunate"', block)
        self.assertIn("PERF_MARGIN_PCT:", block)
        self.assertIn("PERF_REFERENCE_VERSION: ${{ steps.release.outputs.version }}", block)
        self.assertIn("BUDGET_MS: ${{ matrix.budget_ms }}", block)

    def test_the_margin_is_the_starting_value_the_card_names(self) -> None:
        """The card's 25 % lives in the matrix beside the budget it no longer enforces."""
        self.assertIn("margin_pct: 25", self.workflow)
        self.assertIn("budget_ms: 300", self.workflow)


if __name__ == "__main__":
    unittest.main()
