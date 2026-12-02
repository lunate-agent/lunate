#!/usr/bin/env python3
"""Fail a pull request that edits `openspec/specs/**` without archiving a change in the same PR.

The source-of-truth specs are produced by `openspec archive <change>`: the command syncs the
change's delta into `openspec/specs/` and moves the change into `openspec/changes/archive/`. Editing
a spec by hand skips the delta, the design and the record — and that is exactly how the bash guard
(#241/#313) reached `main` with 33 hand-written spec lines and no change behind them.

A legitimate spec change therefore always carries its archive entry in the same diff, with one
exception: a change may edit a spec's `## Purpose` section directly when it alters the capability's
scope, in the same change and Purpose-only, because a Purpose is not a requirement and cannot go
stale through a delta. This check accepts a diff whose every changed line sits inside `## Purpose` on
both the base and the `HEAD` side, and keeps refusing every hunk that reaches a requirement, a
scenario or any other prose. A whole-file addition, deletion or rename is never Purpose-only. See the
`repo-quality` spec, "Specs change only through the CLI".

The check does not judge the archived entry's content; `openspec validate --all --strict` does that.

Usage:
    check-spec-archive.py                     # diff origin/main...HEAD
    check-spec-archive.py --base <rev>        # diff <rev>...HEAD
    check-spec-archive.py --paths-file <file> # one path per line (tests)
    check-spec-archive.py --paths-file <file> --diff-file <file>  # unified diff instead of git (tests)

With `--diff-file` the `## Purpose` bounds come from the worktree copy of each spec on both sides, so
a test can exercise the classification without a git repository.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SPECS = "openspec/specs/"
ARCHIVE = "openspec/changes/archive/"
PURPOSE = "## Purpose"

FILE_HEADER = re.compile(r"^diff --git a/(?P<old>.+) b/(?P<new>.+)$")
HUNK = re.compile(r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@")
STRUCTURAL = ("new file mode", "deleted file mode", "rename from", "rename to", "Binary files")


@dataclass(frozen=True)
class ChangedRange:
    """One side of one hunk, as 1-based line numbers; `end < start` marks an insertion point."""

    side: str
    start: int
    end: int


@dataclass
class FileDiff:
    ranges: list[ChangedRange] = field(default_factory=list)
    structural: bool = False


def changed_paths(base: str | None, paths_file: str | None) -> list[str]:
    if paths_file:
        return [line.strip() for line in Path(paths_file).read_text().splitlines() if line.strip()]
    if not base:
        base = "origin/main"
    result = subprocess.run(
        ["git", "diff", "--name-only", f"{base}...HEAD"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(f"check-spec-archive: git diff against {base} failed: {result.stderr.strip()}")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def git(*arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=REPOSITORY_ROOT, capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(f"check-spec-archive: git {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout


def parse_diff(diff: str) -> dict[str, FileDiff]:
    """Split a unified diff into one `FileDiff` per new-side path."""
    files: dict[str, FileDiff] = {}
    current: FileDiff | None = None
    for line in diff.splitlines():
        header = FILE_HEADER.match(line)
        if header:
            current = files.setdefault(header.group("new"), FileDiff())
            continue
        if current is None:
            continue
        hunk = HUNK.match(line)
        if hunk:
            old_start = int(hunk.group("old_start"))
            old_count = 1 if hunk.group("old_count") is None else int(hunk.group("old_count"))
            new_start = int(hunk.group("new_start"))
            new_count = 1 if hunk.group("new_count") is None else int(hunk.group("new_count"))
            current.ranges.append(ChangedRange("old", old_start, old_start + old_count - 1))
            current.ranges.append(ChangedRange("new", new_start, new_start + new_count - 1))
            continue
        if line.startswith(STRUCTURAL):
            current.structural = True
    return files


def purpose_bounds(text: str) -> tuple[int, int] | None:
    """The 1-based inclusive line range of the `## Purpose` section, or None when there is none."""
    lines = text.splitlines()
    start = None
    for number, line in enumerate(lines, 1):
        if not line.startswith("## "):
            continue
        if start is None:
            if line.strip() == PURPOSE:
                start = number
        else:
            return (start, number - 1)
    return None if start is None else (start, len(lines))


def inside(bounds: tuple[int, int] | None, changed: ChangedRange) -> bool:
    if bounds is None:
        return False
    first, last = bounds
    if changed.end < changed.start:
        return first <= changed.start <= last
    return first <= changed.start and changed.end <= last


def purpose_only(
    paths: list[str], diff: dict[str, FileDiff], old: dict[str, str], new: dict[str, str]
) -> set[str]:
    allowed = set()
    for path in paths:
        file = diff.get(path)
        if file is None or file.structural or path not in old or path not in new:
            continue
        old_bounds = purpose_bounds(old[path])
        new_bounds = purpose_bounds(new[path])
        if all(
            inside(old_bounds if changed.side == "old" else new_bounds, changed)
            for changed in file.ranges
        ):
            allowed.add(path)
    return allowed


def blob(revision: str, path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{revision}:{path}"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout if result.returncode == 0 else None


def purpose_only_from_git(paths: list[str], base: str | None) -> set[str]:
    if not paths:
        return set()
    if not base:
        base = "origin/main"
    diff = parse_diff(git("diff", "-U0", f"{base}...HEAD", "--", *paths))
    older = git("merge-base", base, "HEAD").strip()
    old = {path: blob(older, path) for path in paths}
    new = {path: blob("HEAD", path) for path in paths}
    return purpose_only(
        paths,
        diff,
        {path: text for path, text in old.items() if text is not None},
        {path: text for path, text in new.items() if text is not None},
    )


def purpose_only_from_file(paths: list[str], diff_file: str) -> set[str]:
    diff = parse_diff(Path(diff_file).read_text())
    worktree = {}
    for path in paths:
        file = REPOSITORY_ROOT / path
        if file.is_file():
            worktree[path] = file.read_text()
    return purpose_only(paths, diff, worktree, worktree)


def check(paths: list[str], allowed: set[str]) -> list[str]:
    specs = [path for path in paths if path.startswith(SPECS)]
    if not specs:
        return []
    if any(path.startswith(ARCHIVE) for path in paths):
        return []
    refused = [path for path in specs if path not in allowed]
    if not refused:
        return []
    joined = ", ".join(refused[:3]) + ("…" if len(refused) > 3 else "")
    return [
        f"{joined}: spec edited by hand — specs are synced by `openspec archive <change>`, and only a "
        f"`## Purpose`-only edit when the change alters the capability's scope may ride without it; "
        f"add openspec/changes/archive/<YYYY-MM-DD>-<name>/ (and its delta) in the same pull request"
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="git revision to diff against (default: origin/main)")
    parser.add_argument("--paths-file", help="read the path list from a file instead of git")
    parser.add_argument("--diff-file", help="read a unified diff from a file instead of git (tests)")
    arguments = parser.parse_args()

    paths = changed_paths(arguments.base, arguments.paths_file)
    specs = [path for path in paths if path.startswith(SPECS)]
    allowed: set[str] = set()
    if specs and not any(path.startswith(ARCHIVE) for path in paths):
        if arguments.diff_file:
            allowed = purpose_only_from_file(specs, arguments.diff_file)
        elif not arguments.paths_file:
            allowed = purpose_only_from_git(specs, arguments.base)
        for path in sorted(allowed):
            print(f"check-spec-archive: {path}: Purpose-only edit, allowed without an archive")

    diagnostics = check(paths, allowed)
    for line in diagnostics:
        print(f"check-spec-archive: {line}", file=sys.stderr)
    return 1 if diagnostics else 0


if __name__ == "__main__":
    sys.exit(main())
