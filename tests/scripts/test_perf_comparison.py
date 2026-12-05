"""Pins the paired startup comparison: head against the previous release, measured in the same job.

`perf (macos-latest)` used to compare one floor against a constant 300 ms budget on a shared, hosted
runner, so a runner that was busy for the length of the job read as a regression: three `main` pushes
in eight days missed the budget on heads that floor at 136-139 ms in a local `osx-arm64` publish and
touch nothing on the `--version` path (#1037, #1039, #1069). The gate now measures the newest published
release's binary beside the head, on the same runner, moments apart, and fails only on a relative
regression over `PERF_MARGIN_PCT` (#1077, ADR 0005's second addendum).

These tests pin the decision and the report: a head over the margin fails naming both floors, both
medians and the margin; a head inside it passes; an absolute-budget miss alone passes with the budget
in the notice and the job summary; each binary's floor is the faster of its two measurements; and a
reference that cannot be run or read fails closed instead of falling back to the absolute budget.

The verdict is measured in both orders (#1101, ADR 0005's third addendum). Run 47501549878 failed
`main` twice on a head whose only difference from the release it was compared with is a docs commit —
head floors 216 and 297 ms against release floors 122 and 155 ms — while a local publish of the same
head measured 116 ms against the release's 125 ms and the same job had measured it at 91 against 83 ms
two hours earlier. The floors rose on both sides and the release's less, because the release's floor
came from the first pass and the head's from the middle two: a runner getting busier over the four
passes, read as the head's regression. So the head must now be over the margin against the release
pass measured before it AND against the release pass measured after it; a drift lands in one order
only, and a head that is really slower is over the margin in both.

`hyperfine` and both binaries are stubs, so the tests need neither a published build nor a
measurement.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PERF = REPOSITORY_ROOT / "scripts" / "perf.sh"

# The shim answers `--version`, then answers measurement N with the payload a test staged for it, and
# records the command it was asked to measure so a test can read the order back. `{cases}` maps the
# one-based measurement number to the `cat` line that writes its payload.
HYPERFINE_SHIM = """#!/usr/bin/env bash
if [ "$1" = "--version" ]; then
  echo "hyperfine 2.0.0"
  exit 0
fi
last=""
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    --export-json)
      out="$2"
      shift 2
      ;;
    *)
      last="$1"
      shift
      ;;
  esac
done
printf '%s\\n' "$last" >>"{order}"
if [ -f "{counter}" ]; then
  n="$(cat "{counter}")"
else
  n=0
fi
n=$((n + 1))
echo "$n" >"{counter}"
case "$n" in
{cases}
  *)
    echo "perf shim: unexpected measurement $n" >&2
    exit 1
    ;;
esac
exit 0"""


def timing(floor: float, median: float) -> str:
    """One measurement in the shape hyperfine 2.x writes, with floor and median in seconds."""
    return json.dumps(
        {
            "results": [
                {
                    "command": "x",
                    "summary": {
                        "time_wall_clock": {
                            "unit": "second",
                            "count": 3,
                            "mean": 0.011,
                            "stddev": 0.001,
                            "median": median,
                            "min": floor,
                            "max": 0.013,
                        }
                    },
                }
            ]
        }
    )


UNREADABLE = '{"results": [{"command": "x"}]}'


class PerfComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp(prefix="lunate-perf-compare-"))
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.directory)], check=False))
        self.head = self.binary("head")
        self.release = self.binary("release")
        self.shim = self.directory / "bin"
        self.shim.mkdir()
        self.summary = self.directory / "summary.md"
        self.order = self.directory / "order.txt"

    def binary(self, name: str, status: int = 0) -> Path:
        path = self.directory / name
        path.write_text(f"#!/usr/bin/env bash\nexit {status}\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def stage(self, name: str, payload: str) -> Path:
        path = self.directory / name
        path.write_text(payload, encoding="utf-8")
        return path

    def hyperfine(self, measurements: list[str]) -> None:
        """Stage one payload per measurement, in the order perf.sh will take them."""
        cases = "\n".join(
            f'    {number}) cat "{self.stage(f"measurement-{number}.json", payload)}" >"$out" ;;'
            for number, payload in enumerate(measurements, start=1)
        )
        path = self.shim / "hyperfine"
        path.write_text(
            HYPERFINE_SHIM.format(
                order=self.order, counter=self.directory / "counter", cases=cases
            ),
            encoding="utf-8",
        )
        path.chmod(0o755)

    def measured_order(self) -> list[str]:
        return [line for line in self.order.read_text(encoding="utf-8").splitlines() if line]

    def run_perf(
        self,
        budget: str = "300",
        summary: bool = False,
        margin: str = "25",
        version: str | None = "0.1.0",
        reference: Path | None = None,
    ) -> subprocess.CompletedProcess:
        environment = {
            key: value
            for key, value in os.environ.items()
            if key not in ("GITHUB_STEP_SUMMARY", "PERF_REFERENCE_VERSION", "PERF_REFERENCE")
        }
        environment.update(
            {
                "PATH": f"{self.shim}:{environment['PATH']}",
                "BUDGET_MS": budget,
                "PERF_RUNS": "2",
                "PERF_WARMUP": "0",
                "PERF_RESULTS": str(self.directory / "perf.json"),
                "PERF_MARGIN_PCT": margin,
                "PERF_REFERENCE": str(reference or self.release),
            }
        )
        if version is not None:
            environment["PERF_REFERENCE_VERSION"] = version
        if summary:
            environment["GITHUB_STEP_SUMMARY"] = str(self.summary)
        return subprocess.run(
            ["bash", str(PERF), str(self.head)],
            capture_output=True,
            text=True,
            env=environment,
            check=False,
        )

    def test_a_head_over_the_margin_fails_naming_both_numbers_and_the_margin(self) -> None:
        """The red is triaged from the run: both floors, both medians, both orders and the margin."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.130, 0.140),
                timing(0.130, 0.140),
                timing(0.100, 0.110),
            ]
        )

        result = self.run_perf()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(
            "::error::perf: startup regression: head floor 130 ms (median 140 ms) vs release 0.1.0 "
            "floor 100 ms (median 110 ms): +30%, over the 25% margin in both measurement orders "
            "(+30% after a release pass, +30% before one); absolute budget 300 ms (information only)",
            result.stdout,
        )

    def test_a_machine_that_gets_busier_does_not_redden_the_leg(self) -> None:
        """Run 47501549878's shape: the head is measured while the runner gets slower."""
        self.hyperfine(
            [
                timing(0.122, 0.180),
                timing(0.216, 0.320),
                timing(0.297, 0.355),
                timing(0.310, 0.370),
            ]
        )

        result = self.run_perf()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("::error::", result.stdout)
        self.assertIn(
            "head floor 216 ms (median 320 ms) vs release 0.1.0 floor 122 ms (median 180 ms): "
            "+77%, within the 25% margin in one measurement order only (+77% after a release pass, "
            "-4% before one), which is a machine that drifted across the four passes, not a "
            "regression; absolute budget 300 ms (information only)",
            result.stdout,
        )

    def test_a_machine_that_gets_quieter_does_not_redden_the_leg(self) -> None:
        """The mirrored drift cancels too: the release measured last is the slow one."""
        self.hyperfine(
            [
                timing(0.300, 0.330),
                timing(0.310, 0.340),
                timing(0.200, 0.230),
                timing(0.150, 0.180),
            ]
        )

        result = self.run_perf()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("::error::", result.stdout)
        self.assertIn(
            "head floor 200 ms (median 230 ms) vs release 0.1.0 floor 150 ms (median 180 ms): "
            "+33%, within the 25% margin in one measurement order only (+3% after a release pass, "
            "+33% before one), which is a machine that drifted across the four passes, not a "
            "regression; absolute budget 300 ms (information only)",
            result.stdout,
        )

    def test_a_head_exactly_at_the_margin_passes(self) -> None:
        """The gate is `more than` the margin: exactly 25 % is still a pass."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.125, 0.130),
                timing(0.125, 0.130),
                timing(0.100, 0.110),
            ]
        )

        result = self.run_perf()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("::error::", result.stdout)
        self.assertIn(
            "+25%, within the 25% margin in both measurement orders (+25% after a release pass, "
            "+25% before one)",
            result.stdout,
        )

    def test_an_absolute_budget_miss_alone_does_not_fail(self) -> None:
        """The budget is information on this leg: a busy runner over it is not a red."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.120, 0.130),
                timing(0.120, 0.130),
                timing(0.100, 0.110),
            ]
        )

        result = self.run_perf(budget="5")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("::error::", result.stdout)
        self.assertIn("absolute budget 5 ms (information only)", result.stdout)

    def test_the_run_summary_carries_both_measurements_and_the_margin(self) -> None:
        """The job summary renders on the public run page, so it carries the pair, not only the ratio."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.120, 0.130),
                timing(0.120, 0.130),
                timing(0.100, 0.110),
            ]
        )

        result = self.run_perf(summary=True)
        written = self.summary.read_text(encoding="utf-8")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("head floor 120 ms (median 130 ms)", written)
        self.assertIn("release 0.1.0 floor 100 ms (median 110 ms)", written)
        self.assertIn("+20%, within the 25% margin in both measurement orders", written)
        self.assertIn("+20% after a release pass, +20% before one", written)
        self.assertIn("absolute budget 300 ms", written)

    def test_the_release_is_measured_before_then_after_the_head(self) -> None:
        """The order is release, head, head, release: each head pass is paired with a release pass."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.120, 0.130),
                timing(0.120, 0.130),
                timing(0.100, 0.110),
            ]
        )

        self.run_perf()

        commands = self.measured_order()
        self.assertEqual(len(commands), 4, commands)
        self.assertEqual(commands[0], f"{self.release} --version")
        self.assertEqual(commands[1], f"{self.head} --version")
        self.assertEqual(commands[2], f"{self.head} --version")
        self.assertEqual(commands[3], f"{self.release} --version")

    def test_the_quieter_of_the_two_measurements_is_each_binarys_floor(self) -> None:
        """Interference only adds time, so the fastest pass estimates what each binary costs."""
        self.hyperfine(
            [
                timing(0.100, 0.110),
                timing(0.130, 0.140),
                timing(0.120, 0.150),
                timing(0.090, 0.105),
            ]
        )

        result = self.run_perf()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(
            "head floor 120 ms (median 140 ms) vs release 0.1.0 floor 90 ms (median 105 ms): +33%",
            result.stderr,
        )

    def test_an_unreadable_reference_measurement_fails_closed(self) -> None:
        """A missing number is never a pass, and never a fallback to the absolute budget."""
        self.hyperfine([UNREADABLE, timing(0.120, 0.130), timing(0.120, 0.130), UNREADABLE])

        result = self.run_perf()

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(
            "::error::perf: could not read the release (first pass) startup measurement",
            result.stdout,
        )

    def test_a_reference_that_cannot_run_fails_closed(self) -> None:
        """The reference half is part of the measurement: if it cannot run, the step says so."""
        self.hyperfine([timing(0.100, 0.110)] * 4)
        broken = self.binary("broken-release", status=1)

        result = self.run_perf(reference=broken)

        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("::error::perf: preflight failed", result.stdout)
        self.assertIn(str(broken), result.stdout)


if __name__ == "__main__":
    unittest.main()
