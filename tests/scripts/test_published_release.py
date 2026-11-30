"""Pins the one definition of the newest published stable release (#723).

`scripts/docs-sync` and `scripts/check-channel-manifests.py` both ask
`scripts/published_release.py`. The release exists exactly when its `SHA256SUMS` asset resolves, so
a stable tag whose release workflow failed before attaching assets is skipped, and the previous
published release stays current until the release actually exists.
"""

import contextlib
import io
import sys
import unittest
import urllib.error
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY_ROOT / "scripts"))

import published_release  # noqa: E402  (the scripts directory is on sys.path above)

SUMS = {"lunate-osx-arm64.tar.gz": "a" * 64}


def missing(tag: str) -> dict[str, str]:
    raise published_release.ReleaseMissing(f"{tag} has no SHA256SUMS asset")


SUMS_BODY = b"a" * 64 + b"  lunate-osx-arm64.tar.gz\n"


class _Response:
    """The narrowest shape `urlopen` returns: a context manager over `read()`."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *exc_info: object) -> bool:
        return False


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        published_release.SUMS_URL.format(tag="v0.8.0"),
        code,
        f"status {code}",
        {},  # type: ignore[arg-type]  (headers are unread)
        None,
    )


def _fetch(
    answers: list[object],
) -> tuple[dict[str, str] | None, list[float], list[str], str]:
    """Run `fetch_sums` against a fake transport and a recording clock.

    `answers` is consumed one per attempt: an exception is raised, bytes are served. A result of `None`
    means the call raised, which the caller asserts on with `assertRaises` around a fresh call.
    """
    waits: list[float] = []
    opened: list[str] = []
    remaining = list(answers)

    def open_url(url: str, timeout: float | None = None) -> _Response:
        opened.append(url)
        answer = remaining.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        assert isinstance(answer, bytes)
        return _Response(answer)

    stderr = io.StringIO()
    sums: dict[str, str] | None = None
    with contextlib.redirect_stderr(stderr):
        sums = published_release.fetch_sums(
            "v0.8.0", sleep=waits.append, open_url=open_url
        )
    return sums, waits, opened, stderr.getvalue()


class PublishedReleaseTests(unittest.TestCase):
    def test_skips_a_stable_tag_whose_release_assets_are_missing(self) -> None:
        calls: list[str] = []

        def fetch(tag: str) -> dict[str, str]:
            calls.append(tag)
            if tag == "v0.3.0":
                return missing(tag)
            return SUMS

        current = published_release.newest_published_tag(["v0.3.0", "v0.2.1"], fetch)

        self.assertEqual(current, "v0.2.1")
        self.assertEqual(calls, ["v0.3.0", "v0.2.1"])

    def test_moves_to_the_new_release_once_its_asset_appears(self) -> None:
        published = {"v0.2.1"}

        def fetch(tag: str) -> dict[str, str]:
            if tag not in published:
                return missing(tag)
            return SUMS

        tags = ["v0.3.0", "v0.2.1"]
        self.assertEqual(
            published_release.newest_published_tag(tags, fetch), "v0.2.1"
        )

        published.add("v0.3.0")
        self.assertEqual(
            published_release.newest_published_tag(tags, fetch), "v0.3.0"
        )

    def test_no_published_release_is_a_clear_failure(self) -> None:
        with self.assertRaises(published_release.ReleaseError) as raised:
            published_release.newest_published_tag(["v0.3.0"], missing)

        self.assertIn("no published stable release", str(raised.exception))

    def test_an_unreachable_host_is_not_an_unpublished_release(self) -> None:
        def unavailable(tag: str) -> dict[str, str]:
            raise published_release.ReleaseUnavailable(f"cannot fetch {tag}")

        with self.assertRaises(published_release.ReleaseUnavailable):
            published_release.newest_published_tag(["v0.3.0", "v0.2.1"], unavailable)

    def test_prereleases_and_unrelated_tags_are_not_releases(self) -> None:
        tags = published_release.parse_stable_tags(
            ["v0.3.0-rc.3", "v0.3.0", "backup/local-637", "v0.2.1"]
        )

        self.assertEqual(tags, ["v0.3.0", "v0.2.1"])

    def test_the_readme_form_drops_the_tag_prefix(self) -> None:
        self.assertEqual(published_release.tag_version("v0.3.0"), "0.3.0")
        self.assertEqual(published_release.tag_version("0.3.0"), "0.3.0")
        with self.assertRaises(published_release.ReleaseError):
            published_release.tag_version("v0.3.0-rc.1")


class TransientFetchTests(unittest.TestCase):
    """#1085: one lost answer from the release host is not a verdict on the manifests."""

    def http_error(self, code: int) -> urllib.error.HTTPError:
        """An HTTPError the test closes, so it does not surface as a ResourceWarning."""
        error = _http_error(code)
        self.addCleanup(error.close)
        return error

    def test_a_transient_http_status_is_retried(self) -> None:
        sums, waits, opened, stderr = _fetch([self.http_error(503), SUMS_BODY])

        self.assertEqual(sums, published_release.parse_sums(SUMS_BODY.decode()))
        self.assertEqual(waits, [2.0])
        self.assertEqual(len(opened), 2)
        self.assertIn("HTTP 503", stderr)
        self.assertIn("attempt 2 of 4", stderr)

    def test_a_transport_error_is_retried(self) -> None:
        sums, waits, opened, stderr = _fetch(
            [ConnectionResetError("reset by peer"), SUMS_BODY]
        )

        self.assertEqual(sums, published_release.parse_sums(SUMS_BODY.decode()))
        self.assertEqual(waits, [2.0])
        self.assertEqual(len(opened), 2)
        self.assertIn("reset by peer", stderr)

    def test_the_waits_grow_and_stop_at_the_budget(self) -> None:
        waits: list[float] = []
        remaining = [published_release.RETRY_ATTEMPTS]

        def open_url(url: str, timeout: float | None = None) -> _Response:
            remaining[0] -= 1
            if remaining[0] == 0:
                return _Response(SUMS_BODY)
            raise self.http_error(429)

        with contextlib.redirect_stderr(io.StringIO()):
            published_release.fetch_sums(
                "v0.8.0", sleep=waits.append, open_url=open_url
            )

        self.assertEqual(waits, [2.0, 4.0, 8.0])

    def test_a_spent_budget_names_the_attempts_and_the_last_error(self) -> None:
        stderr = io.StringIO()
        opened: list[str] = []

        def open_url(url: str, timeout: float | None = None) -> _Response:
            opened.append(url)
            raise ConnectionResetError("reset by peer")

        with self.assertRaises(published_release.ReleaseUnavailable) as raised:
            with contextlib.redirect_stderr(stderr):
                published_release.fetch_sums(
                    "v0.8.0", sleep=lambda wait: None, open_url=open_url
                )

        message = str(raised.exception)
        self.assertIn("v0.8.0/SHA256SUMS", message)
        self.assertIn("4 attempts", message)
        self.assertIn("reset by peer", message)
        self.assertEqual(len(opened), published_release.RETRY_ATTEMPTS)

    def test_a_missing_release_is_not_retried(self) -> None:
        waits: list[float] = []

        def open_url(url: str, timeout: float | None = None) -> _Response:
            raise self.http_error(404)

        with self.assertRaises(published_release.ReleaseMissing):
            published_release.fetch_sums(
                "v0.8.0", sleep=waits.append, open_url=open_url
            )

        self.assertEqual(waits, [])

    def test_a_malformed_checksum_file_is_not_retried(self) -> None:
        waits: list[float] = []
        opened: list[str] = []

        def open_url(url: str, timeout: float | None = None) -> _Response:
            opened.append(url)
            return _Response(b"not-a-digest  lunate-osx-arm64.tar.gz\n")

        with self.assertRaises(published_release.ReleaseError):
            published_release.fetch_sums(
                "v0.8.0", sleep=waits.append, open_url=open_url
            )

        self.assertEqual(waits, [])
        self.assertEqual(len(opened), 1)

    def test_a_request_the_host_refuses_is_not_retried(self) -> None:
        waits: list[float] = []

        def open_url(url: str, timeout: float | None = None) -> _Response:
            raise self.http_error(403)

        with self.assertRaises(published_release.ReleaseUnavailable) as raised:
            published_release.fetch_sums(
                "v0.8.0", sleep=waits.append, open_url=open_url
            )

        self.assertEqual(waits, [])
        self.assertIn("HTTP 403", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
