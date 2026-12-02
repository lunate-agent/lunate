import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CHECKER = REPOSITORY_ROOT / "scripts" / "check-spec-archive.py"
SPEC = "openspec/specs/repo-quality/spec.md"

# The spec above carries its `## Purpose` section on lines 3-5 and its first requirement from line 8,
# so a hunk on line 4 is Purpose-only and a hunk on line 10 reaches a requirement.
PURPOSE_ONLY_DIFF = f"""\
diff --git a/{SPEC} b/{SPEC}
index 1234567..89abcde 100644
--- a/{SPEC}
+++ b/{SPEC}
@@ -4,1 +4,1 @@
-old Purpose text
+Repository quality conventions, with the capability's scope corrected.
"""

REQUIREMENT_DIFF = f"""\
diff --git a/{SPEC} b/{SPEC}
index 1234567..89abcde 100644
--- a/{SPEC}
+++ b/{SPEC}
@@ -10,1 +10,1 @@
-A requirement's text.
+A re-worded requirement.
"""

PURPOSE_AND_REQUIREMENT_DIFF = f"""\
diff --git a/{SPEC} b/{SPEC}
index 1234567..89abcde 100644
--- a/{SPEC}
+++ b/{SPEC}
@@ -4,1 +4,1 @@
-old Purpose text
+Repository quality conventions, with the capability's scope corrected.
@@ -10,1 +10,1 @@
-A requirement's text.
+A re-worded requirement.
"""

NEW_SPEC_DIFF = """\
diff --git a/openspec/specs/agent-tools/spec.md b/openspec/specs/agent-tools/spec.md
new file mode 100644
index 0000000..1234567
--- /dev/null
+++ b/openspec/specs/agent-tools/spec.md
@@ -0,0 +1,3 @@
+# agent-tools Specification
+## Purpose
+Tool contracts.
"""


def run_check(paths: list[str], diff: str | None = None) -> subprocess.CompletedProcess[str]:
    with tempfile.TemporaryDirectory() as scratch:
        paths_file = Path(scratch) / "paths.txt"
        paths_file.write_text("\n".join(paths) + "\n")
        command = [sys.executable, str(CHECKER), "--paths-file", str(paths_file)]
        if diff is not None:
            diff_file = Path(scratch) / "change.patch"
            diff_file.write_text(diff)
            command += ["--diff-file", str(diff_file)]
        return subprocess.run(command, capture_output=True, text=True, check=False)


class SpecArchiveTests(unittest.TestCase):
    def test_a_hand_edited_spec_is_refused(self) -> None:
        result = run_check(["openspec/specs/agent-tools/spec.md"])

        self.assertEqual(1, result.returncode)
        self.assertIn("spec edited by hand", result.stderr)
        self.assertIn("openspec archive <change>", result.stderr)

    def test_a_spec_with_its_archive_entry_is_allowed(self) -> None:
        result = run_check(
            [
                "openspec/specs/agent-tools/spec.md",
                "openspec/changes/archive/2026-10-30-bash-guard/specs/agent-tools/spec.md",
            ]
        )

        self.assertEqual(0, result.returncode, result.stderr)

    def test_an_archive_without_a_spec_change_is_allowed(self) -> None:
        # Archiving a change whose delta lands in a spec that is already merged touches only the
        # archive; nothing here should fire.
        result = run_check(["openspec/changes/archive/2026-10-30-bash-guard/proposal.md"])

        self.assertEqual(0, result.returncode)

    def test_code_changes_are_ignored(self) -> None:
        result = run_check(["src/Lunate.Coding/BashGuard.cs", "docs/guide.md"])

        self.assertEqual(0, result.returncode)

    def test_a_purpose_only_edit_needs_no_archive(self) -> None:
        result = run_check([SPEC], PURPOSE_ONLY_DIFF)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Purpose-only edit", result.stdout)

    def test_a_requirement_edit_needs_an_archive(self) -> None:
        result = run_check([SPEC], REQUIREMENT_DIFF)

        self.assertEqual(1, result.returncode)
        self.assertIn(SPEC, result.stderr)
        self.assertIn("openspec archive <change>", result.stderr)

    def test_a_purpose_edit_that_reaches_a_requirement_is_refused(self) -> None:
        result = run_check([SPEC], PURPOSE_AND_REQUIREMENT_DIFF)

        self.assertEqual(1, result.returncode)
        self.assertIn(SPEC, result.stderr)

    def test_a_new_spec_is_never_purpose_only(self) -> None:
        result = run_check(["openspec/specs/agent-tools/spec.md"], NEW_SPEC_DIFF)

        self.assertEqual(1, result.returncode)
        self.assertIn("spec edited by hand", result.stderr)


if __name__ == "__main__":
    unittest.main()
