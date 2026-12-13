"""Pins the base the platform gate judges a change by (#1174).

The two release-state checks -- the channel-manifest guard and the README's version region -- are
green on a tree that did not move them, even when a release was published after that tree's base.
That tolerance is only sound when the base is the change's own base. On a push to `main` the full
checkout puts `origin/main` at the pushed head, so `scripts/verify.sh`'s fallback would compare the
tree with itself: `manifests_moved` would see nothing moved and a change that moves `packaging/**`
or the version region would never be held to the release it carries.

The `platform` job therefore supplies the base to the gate: the pushed range's start on a push and
the base commit on a pull request. A ref's first push has no range before it (its `before` is all
zero), so the job marks that run explicitly strict. The nightly supplies none, so a channel update
that was never merged is still red within a day.

`release_base` is the one place that decides what "no base" means: when neither the event nor the
marker supplies a readable revision distinct from the checked-out head, the checks run strict. That
covers a manual dispatch of `main`, where the fallback `origin/main` is the head itself, without an
event-specific case that a later trigger could miss.

These tests read the workflow as text -- there is no YAML parser in the gate's Python, and the
assertions are about wiring, not about a parsed document -- and they run `release_base` itself, so a
strict first push, a dispatch on `main` and a base equal to the head are proven by their verdict
rather than by the text that marks them.
"""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
CI_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml"
VERIFY = REPOSITORY_ROOT / "scripts" / "verify.sh"

ZERO_SHA = "0" * 40


def text_of(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def job_block(text: str, job: str) -> str:
    """One job's block, from its two-space key to the next two-space key."""
    lines = []
    inside = False
    for line in without_comments(text).splitlines():
        if line == f"  {job}:":
            inside = True
            continue
        if inside and re.fullmatch(r"  [A-Za-z0-9_-]+:", line):
            break
        if inside:
            lines.append(line)
    return "\n".join(lines)


def function_body(text: str, name: str) -> str:
    """The body of a shell function, from its opening line to its closing brace."""
    start = text.index(f"{name}() {{")
    end = text.index("\n}\n", start)
    return text[start:end]


class PlatformJobBaseTests(unittest.TestCase):
    def platform_job(self) -> str:
        block = job_block(text_of(CI_WORKFLOW), "platform")
        self.assertTrue(block, "ci.yml has no `platform` job")
        return block

    def test_the_platform_job_supplies_the_pushed_range_start(self) -> None:
        # `origin/main` is the pushed head on a push to main: the base has to come from the event.
        block = self.platform_job()

        self.assertIn("${{ github.event.before }}", block)

    def test_the_platform_job_supplies_the_pull_requests_base_commit(self) -> None:
        block = self.platform_job()

        self.assertIn("${{ github.event.pull_request.base.sha }}", block)

    def test_the_base_reaches_the_gate_through_the_environment(self) -> None:
        # `scripts/verify.sh` reads GITHUB_BASE_SHA (release_base), so the job exports that name.
        block = self.platform_job()

        self.assertIn('echo "GITHUB_BASE_SHA=${base}" >>"${GITHUB_ENV}"', block)

    def test_the_base_is_resolved_before_the_gate_runs(self) -> None:
        block = self.platform_job()

        self.assertLess(
            block.index('echo "GITHUB_BASE_SHA=${base}"'),
            block.index("scripts/verify.sh --profile platform"),
        )

    def test_a_refs_first_push_is_explicitly_strict(self) -> None:
        # An all-zero `before` is a first push: there is no range, so the job has to say so rather
        # than leave `release_base` to fall back to `origin/main`, the pushed head.
        block = self.platform_job()

        self.assertIn(ZERO_SHA, block)
        self.assertIn('echo "GITHUB_BASE_STRICT=1" >>"${GITHUB_ENV}"', block)

    def test_the_strict_marker_reaches_the_gate_through_the_environment(self) -> None:
        block = self.platform_job()

        self.assertLess(
            block.index('echo "GITHUB_BASE_STRICT=1"'),
            block.index("scripts/verify.sh --profile platform"),
        )

    def test_the_platform_job_still_carries_the_pushed_range(self) -> None:
        block = self.platform_job()

        self.assertIn("fetch-depth: 0", block)

    def test_the_nightly_is_not_given_a_base(self) -> None:
        # A channel update that was never merged must still red the nightly within a day.
        block = self.platform_job()

        self.assertNotIn("schedule", block)
        self.assertIn('pull_request) base="${PULL_REQUEST_BASE_SHA}"', block)

    def test_a_failing_base_step_fails_the_job(self) -> None:
        block = self.platform_job()

        self.assertNotIn("continue-on-error", block)
        self.assertNotIn("|| true", block)

    def test_a_manual_dispatch_is_left_to_the_strict_fallback(self) -> None:
        # The job resolves the two events that carry a base. Every other event -- workflow_dispatch
        # included -- reaches `release_base` with none, and that rule lives there once rather than
        # in a case here that a later trigger could miss.
        block = self.platform_job()

        self.assertNotIn("workflow_dispatch", block)


class ReleaseBaseTests(unittest.TestCase):
    def release_base(self) -> str:
        body = function_body(without_comments(text_of(VERIFY)), "release_base")
        self.assertTrue(body, "verify.sh has no `release_base` helper")
        return body

    def test_the_gate_reads_the_supplied_base(self) -> None:
        body = self.release_base()

        self.assertIn("GITHUB_BASE_SHA", body)

    def test_the_nightly_keeps_the_strict_verdict(self) -> None:
        body = self.release_base()

        self.assertIn('"schedule"', body)
        self.assertIn('echo ""', body)

    def test_a_local_run_keeps_origin_main(self) -> None:
        body = self.release_base()

        self.assertIn("origin/main", body)

    def test_the_strict_marker_wins_over_the_fallback(self) -> None:
        # The job exports the marker, not a base; verify.sh has to read it before choosing
        # `origin/main`, or the first push compares the tree with itself.
        body = self.release_base()

        self.assertIn("GITHUB_BASE_STRICT", body)

    def test_the_fallback_resolves_the_base_against_the_checked_out_head(self) -> None:
        # A string comparison is not enough: `origin/main` on `main` is the head under another
        # name, so `release_base` has to resolve both revisions before it echoes the fallback.
        body = self.release_base()

        self.assertIn("rev-parse", body)
        self.assertIn("HEAD", body)


def git(root: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def repository_with_origin_main_at_head() -> tuple[tempfile.TemporaryDirectory, Path, str]:
    """A repository whose `origin/main` names the checked-out head, as it does on `main`."""
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "file").write_text("one", encoding="utf-8")
    git(root, "add", "file")
    git(root, "commit", "-q", "-m", "one")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return directory, root, git(root, "rev-parse", "HEAD")


def repository_with_origin_main_before_head() -> tuple[tempfile.TemporaryDirectory, Path, str, str]:
    """A repository on a branch, where `origin/main` is a readable base distinct from the head."""
    directory = tempfile.TemporaryDirectory()
    root = Path(directory.name)
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / "file").write_text("one", encoding="utf-8")
    git(root, "add", "file")
    git(root, "commit", "-q", "-m", "one")
    base = git(root, "rev-parse", "HEAD")
    (root / "file").write_text("two", encoding="utf-8")
    git(root, "commit", "-q", "-am", "two")
    git(root, "update-ref", "refs/remotes/origin/main", base)
    return directory, root, base, git(root, "rev-parse", "HEAD")


def run_release_base(cwd: Path | None = None, **environment: str) -> str:
    """Source `release_base` and return the base it prints under `environment`."""
    body = function_body(without_comments(text_of(VERIFY)), "release_base")
    cleaned = {
        key: value
        for key, value in os.environ.items()
        if key not in {"GITHUB_BASE_SHA", "GITHUB_BASE_STRICT", "GITHUB_EVENT_NAME"}
    }
    cleaned.update(environment)
    result = subprocess.run(
        ["bash", "-c", f"{body}\n}}\nrelease_base\n"],
        cwd=cwd or REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=cleaned,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


class ReleaseBaseBehaviourTests(unittest.TestCase):
    def test_a_supplied_base_is_used(self) -> None:
        directory, root, base, _ = repository_with_origin_main_before_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(run_release_base(cwd=root, GITHUB_BASE_SHA=base), base)

    def test_a_first_push_is_strict_with_no_base_supplied(self) -> None:
        self.assertEqual(run_release_base(GITHUB_BASE_STRICT="1"), "")

    def test_a_first_push_does_not_fall_back_to_the_pushed_head(self) -> None:
        # A stale GITHUB_BASE_SHA must not make the strict marker a no-op either.
        self.assertEqual(
            run_release_base(GITHUB_BASE_STRICT="1", GITHUB_BASE_SHA="origin/main"), ""
        )

    def test_a_local_run_still_uses_origin_main(self) -> None:
        directory, root, _, _ = repository_with_origin_main_before_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(run_release_base(cwd=root), "origin/main")

    def test_a_manual_dispatch_on_main_is_strict(self) -> None:
        # A dispatch supplies neither a push range nor a pull request base; on `main` the fallback
        # `origin/main` is the head, so the release checks have to take the strict verdict.
        directory, root, _ = repository_with_origin_main_at_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(run_release_base(cwd=root, GITHUB_EVENT_NAME="workflow_dispatch"), "")

    def test_a_manual_dispatch_on_a_branch_uses_origin_main(self) -> None:
        # A dispatch is not forced strict when a readable base distinct from the head exists.
        directory, root, _, _ = repository_with_origin_main_before_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(
            run_release_base(cwd=root, GITHUB_EVENT_NAME="workflow_dispatch"), "origin/main"
        )

    def test_a_base_equal_to_the_checked_out_head_is_strict(self) -> None:
        directory, root, _, head = repository_with_origin_main_before_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(run_release_base(cwd=root, GITHUB_BASE_SHA=head), "")

    def test_an_unreadable_base_is_strict(self) -> None:
        # The checks treat an unknown revision as strict; `release_base` must not hand it on as if
        # it were the change's base.
        self.assertEqual(run_release_base(GITHUB_BASE_SHA="abc123"), "")

    def test_the_nightly_is_strict(self) -> None:
        directory, root, _ = repository_with_origin_main_at_head()
        self.addCleanup(directory.cleanup)

        self.assertEqual(run_release_base(cwd=root, GITHUB_EVENT_NAME="schedule"), "")


class WiringTests(unittest.TestCase):
    def test_the_platform_profile_runs_this_test(self) -> None:
        """An unrun test is not a check: the platform job proves the base on every run."""
        text = without_comments(text_of(VERIFY))

        self.assertIn("tests/scripts/test_verify_base.py", text)


if __name__ == "__main__":
    unittest.main()
