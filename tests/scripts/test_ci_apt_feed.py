"""Pins the apt workaround that keeps the Linux legs installable (#1194).

The `ubuntu-latest` image lists a `packages.microsoft.com` feed for the .NET toolchain it ships.
That feed publishes no index for the image's release (`resolute`, 26.04) and answers 403, so
`apt-get update` fails before it reads the Ubuntu archive and the bubblewrap and VHS installs never
run. Both workflows drop every matching feed before their first `apt-get update`.

These tests read the workflows as text, like the other workflow wiring tests: the failure only
appears on a hosted runner, so the step's presence and order are what a pull request can check.
"""

import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = [
    REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml",
    REPOSITORY_ROOT / ".github" / "workflows" / "mermaid-media.yml",
]

DROP_STEP = "      - name: Drop the unreachable Microsoft package feed (Linux)"
APT_UPDATE = "sudo apt-get update"


class AptFeedTests(unittest.TestCase):
    def test_every_linux_apt_update_drops_the_microsoft_feed_first(self) -> None:
        for workflow in WORKFLOWS:
            text = workflow.read_text(encoding="utf-8")
            with self.subTest(workflow=workflow.name):
                drop = text.find(DROP_STEP)
                update = text.find(APT_UPDATE)

                self.assertGreaterEqual(
                    drop, 0, f"{workflow.name} has no step that drops the Microsoft feed"
                )
                self.assertGreaterEqual(
                    update, 0, f"{workflow.name} has no apt-get update to protect"
                )
                self.assertLess(
                    drop,
                    update,
                    f"{workflow.name} runs apt-get update before dropping the Microsoft feed",
                )
                self.assertIn(
                    "packages\\.microsoft\\.com",
                    text[drop:update],
                    f"{workflow.name} names the feed only in a comment",
                )


if __name__ == "__main__":
    unittest.main()
