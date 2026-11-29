"""Pins the shard-weight recorder's self-test against the macOS runner's `TMPDIR`.

`TMPDIR` on a macOS runner is `/var/folders/.../T/`, with a trailing slash, so the self-test's
`mktemp -d "${TMPDIR}/lunate-shard-weights.XXXXXX"` handed back `.../T//lunate-...` while the
recorder stripped `${PWD}/`, which bash normalizes to single slashes. Every project was recorded as
an absolute path, six assertions failed, and `verify (macos-latest, 1/2)`'s `Gate self-tests` stayed
red on `main` in run 46251147648 (#1058). The self-test now normalizes the temp directory, and the
recorder compares its root and the module path with slash runs collapsed.

The failure is macOS-only because a Linux runner's `TMPDIR` has no trailing slash, so this test runs
the self-test under the macOS shape on every platform instead of waiting for the macOS leg.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
RECORDER = REPOSITORY_ROOT / "scripts" / "shard-weights.sh"


class ShardWeightsSelfTestTests(unittest.TestCase):
    def test_the_self_test_passes_with_the_macos_trailing_slash_tmpdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            environment = dict(os.environ)
            environment["TMPDIR"] = Path(tmpdir).as_posix() + "/"
            result = subprocess.run(
                ["bash", str(RECORDER), "--self-test"],
                capture_output=True,
                text=True,
                env=environment,
                check=False,
            )
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("self-test: OK", result.stdout)


if __name__ == "__main__":
    unittest.main()
