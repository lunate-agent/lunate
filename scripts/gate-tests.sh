#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "${SCRIPT_DIR}/lib.sh"

cd "${SCRIPT_DIR}/.."

# Names the check that failed, on stderr and in the check run's annotations.
#
# A red `Gate self-tests` step on `main` is triaged from the run's check run, not from its log: the job
# page of a public run answers "Sign in to view logs", while GitHub keeps every `::error::` line in the
# check run's annotations, where the API returns it without an account. Every failure below therefore
# goes through here, so a red leg names the check it failed in -- the report `scripts/verify.sh` and
# `scripts/perf.sh` already write for their own steps (#1058).
GATE_CHECK=""
GATE_REPORTED=""

gate_fail() {
  GATE_REPORTED=1
  echo "gate-tests: FAIL: $1" >&2
  report_gate_failure "$1"
  exit 1
}

# Records the check that is running, so a failure that reaches no `gate_fail` -- a command dying under
# `set -e`, or the runner killing the step -- still names it instead of leaving the check run with
# nothing but an exit code, which is how this red stayed unattributable (#1058).
gate_check() {
  GATE_CHECK="$1"
  echo "gate-tests: $1"
}

# The step's EXIT trap: the scratch cleanup, and one annotation for a failure nothing named.
gate_exit() {
  local status=$?
  # The scratch cleanup is defined further down: a failure before it exists has nothing to remove, and
  # the trap must not turn that into its own "command not found" exit.
  if declare -F cleanup >/dev/null 2>&1; then
    cleanup
  fi
  if [ "$status" -ne 0 ] && [ -z "$GATE_REPORTED" ]; then
    report_gate_failure "the ${GATE_CHECK:-first} check did not finish: the gate self-tests exited ${status} without naming a failure"
  fi
  return "$status"
}
# Installed before the first check, so even a failure the script's own checks do not see names itself.
trap gate_exit EXIT

# The one sentence of a self-test's own output that says what failed, for the annotation; stderr keeps
# the whole output. A self-test that named nothing reports its last non-empty line, not a shrug.
self_test_failure_line() {
  local output="$1" line
  line="$(printf '%s\n' "$output" | grep -m1 -F 'self-test: FAIL' || true)"
  if [ -z "$line" ]; then
    line="$(printf '%s\n' "$output" | grep -v '^[[:space:]]*$' | tail -n 1 || true)"
  fi
  printf '%s\n' "${line:-the self-test printed no reason}"
}

RID="${RID:-$(detect_rid gate-tests)}"
BINARY="artifacts/publish/${RID}/lunate"
if [ "${RID#win}" != "$RID" ]; then
  BINARY="${BINARY}.exe"
fi

if [ ! -x "$BINARY" ]; then
  echo "gate-tests: run scripts/verify.sh first (or dotnet publish for RID=${RID})" >&2
  gate_fail "published binary not found or not executable: $BINARY"
fi

if ! dotnet csharpier --version >/dev/null 2>&1; then
  gate_fail "csharpier not found; install it with: dotnet tool restore"
fi

gate_check "perf.sh must fail with BUDGET_MS=1"
if BUDGET_MS=1 PERF_RUNS=5 PERF_WARMUP=1 PERF_RESULTS=artifacts/perf-gate-breach.json \
  "${SCRIPT_DIR}/perf.sh" "$BINARY" >/dev/null 2>&1; then
  gate_fail "perf.sh passed with BUDGET_MS=1; budget breach was not detected"
fi

gate_check "perf.sh must pass with BUDGET_MS=999999"
if ! BUDGET_MS=999999 PERF_RUNS=5 PERF_WARMUP=1 PERF_RESULTS=artifacts/perf-gate-pass.json \
  "${SCRIPT_DIR}/perf.sh" "$BINARY" >/dev/null; then
  gate_fail "perf.sh failed with BUDGET_MS=999999"
fi

# The measurement itself: hyperfine 2.x writes its statistics under
# .results[].summary.time_wall_clock, 1.x at the top level, and a JSON that fits
# neither once sailed through as an empty string and an empty comparison — a gate
# that could not read its own number passed. These three shims pin all of it down
# without needing the real hyperfine.
gate_check "perf.sh must read the hyperfine 2.x JSON, gate on its floor, and refuse a JSON it cannot read"
SHIM_DIR="$(mktemp -d)"
shim_hyperfine() {
  cat >"${SHIM_DIR}/hyperfine" <<'SHIM'
#!/usr/bin/env bash
if [ "$1" = "--version" ]; then
  echo "hyperfine 2.0.0"
  exit 0
fi
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    --export-json)
      out="$2"
      shift 2
      ;;
    *) shift ;;
  esac
done
cat >"$out" <<'JSON'
{"results":[{"command":"x","summary":{"time_wall_clock":{"unit":"second","count":3,"mean":0.011,"stddev":0.001,"median":0.012,"min":0.010,"max":0.013}}}]}
JSON
exit 0
SHIM
  chmod +x "${SHIM_DIR}/hyperfine"
}
shim_hyperfine
if ! PATH="${SHIM_DIR}:$PATH" BUDGET_MS=100 PERF_RESULTS=artifacts/perf-shim-pass.json \
  "${SCRIPT_DIR}/perf.sh" "$BINARY" >/dev/null; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh did not read a hyperfine 2.x measurement"
fi
if PATH="${SHIM_DIR}:$PATH" BUDGET_MS=5 PERF_RESULTS=artifacts/perf-shim-floor.json \
  "${SCRIPT_DIR}/perf.sh" "$BINARY" >/dev/null 2>&1; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh passed with a floor above the budget (10 ms against 5 ms)"
fi
cat >"${SHIM_DIR}/hyperfine" <<'SHIM'
#!/usr/bin/env bash
if [ "$1" = "--version" ]; then
  echo "hyperfine 2.0.0"
  exit 0
fi
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    --export-json)
      out="$2"
      shift 2
      ;;
    *) shift ;;
  esac
done
printf '{"results":[{"command":"x"}]}' >"$out"
exit 0
SHIM
chmod +x "${SHIM_DIR}/hyperfine"
if PATH="${SHIM_DIR}:$PATH" PERF_RESULTS=artifacts/perf-shim-unreadable.json \
  "${SCRIPT_DIR}/perf.sh" "$BINARY" >/dev/null 2>&1; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh passed without a readable measurement"
fi

# The paired comparison (#1077): four measurements in the order perf.sh takes them -- release, head,
# head, release -- staged through a counter, so a gate that stopped reading the pair, stopped
# enforcing the margin, or started failing on the absolute budget is red here. The reference binary is
# a stub: only the preflight runs it, the numbers come from the shim.
cat >"${SHIM_DIR}/release-lunate" <<'STUB'
#!/usr/bin/env bash
exit 0
STUB
chmod +x "${SHIM_DIR}/release-lunate"
write_timing() {
  printf '{"results":[{"command":"x","summary":{"time_wall_clock":{"unit":"second","count":3,"mean":0.011,"stddev":0.001,"median":%s,"min":%s,"max":0.013}}}]}' \
    "$2" "$3" >"$1"
}
shim_hyperfine_sequence() {
  rm -f "${SHIM_DIR}/counter"
  cat >"${SHIM_DIR}/hyperfine" <<SHIM
#!/usr/bin/env bash
if [ "\$1" = "--version" ]; then
  echo "hyperfine 2.0.0"
  exit 0
fi
out=""
while [ \$# -gt 0 ]; do
  case "\$1" in
    --export-json)
      out="\$2"
      shift 2
      ;;
    *) shift ;;
  esac
done
if [ -f "${SHIM_DIR}/counter" ]; then
  n="\$(cat "${SHIM_DIR}/counter")"
else
  n=0
fi
n=\$((n + 1))
echo "\$n" >"${SHIM_DIR}/counter"
case "\$n" in
  1) cat "$1" >"\$out" ;;
  2) cat "$2" >"\$out" ;;
  3) cat "$3" >"\$out" ;;
  4) cat "$4" >"\$out" ;;
  *) exit 1 ;;
esac
exit 0
SHIM
  chmod +x "${SHIM_DIR}/hyperfine"
}
run_comparison() {
  env "PATH=${SHIM_DIR}:$PATH" \
    "PERF_REFERENCE=${SHIM_DIR}/release-lunate" \
    PERF_REFERENCE_VERSION=gate-test \
    PERF_RUNS=2 \
    PERF_WARMUP=0 \
    "$@" "${SCRIPT_DIR}/perf.sh" "$BINARY"
}

write_timing "${SHIM_DIR}/release-a.json" 0.012 0.010
write_timing "${SHIM_DIR}/head-a.json" 0.014 0.013
write_timing "${SHIM_DIR}/head-b.json" 0.014 0.013
write_timing "${SHIM_DIR}/release-b.json" 0.012 0.010
shim_hyperfine_sequence \
  "${SHIM_DIR}/release-a.json" "${SHIM_DIR}/head-a.json" \
  "${SHIM_DIR}/head-b.json" "${SHIM_DIR}/release-b.json"
gate_check "perf.sh must fail a head over the margin against the release measured beside it"
if run_comparison BUDGET_MS=300 PERF_MARGIN_PCT=25 \
  PERF_RESULTS=artifacts/perf-gate-compare-breach.json >/dev/null 2>&1; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh passed with the head 13 ms against a 10 ms release (30% over a 25% margin)"
fi

write_timing "${SHIM_DIR}/head-a.json" 0.013 0.012
write_timing "${SHIM_DIR}/head-b.json" 0.013 0.012
shim_hyperfine_sequence \
  "${SHIM_DIR}/release-a.json" "${SHIM_DIR}/head-a.json" \
  "${SHIM_DIR}/head-b.json" "${SHIM_DIR}/release-b.json"
gate_check "perf.sh must pass a head within the margin"
if ! run_comparison BUDGET_MS=300 PERF_MARGIN_PCT=25 \
  PERF_RESULTS=artifacts/perf-gate-compare-pass.json >/dev/null; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh failed a head 12 ms against a 10 ms release (20% within a 25% margin)"
fi

# A machine that drifts across the four passes (#1101, run 47501549878): the head is over the margin
# against the release pass measured before it and within it against the release pass measured after it.
write_timing "${SHIM_DIR}/head-a.json" 0.016 0.013
write_timing "${SHIM_DIR}/head-b.json" 0.019 0.016
write_timing "${SHIM_DIR}/release-b.json" 0.018 0.015
shim_hyperfine_sequence \
  "${SHIM_DIR}/release-a.json" "${SHIM_DIR}/head-a.json" \
  "${SHIM_DIR}/head-b.json" "${SHIM_DIR}/release-b.json"
gate_check "perf.sh must pass a head over the margin in one measurement order only"
rm -f "${SHIM_DIR}/counter"
if ! run_comparison BUDGET_MS=300 PERF_MARGIN_PCT=25 \
  PERF_RESULTS=artifacts/perf-gate-compare-drift.json >/dev/null; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh failed a head 13 ms against 10 ms before it and 16 ms against 15 ms after it: the runner drifted, the head did not"
fi
write_timing "${SHIM_DIR}/head-a.json" 0.013 0.012
write_timing "${SHIM_DIR}/head-b.json" 0.013 0.012
write_timing "${SHIM_DIR}/release-b.json" 0.012 0.010

gate_check "perf.sh must not fail on the absolute budget when the head is within the margin"
rm -f "${SHIM_DIR}/counter"
if ! run_comparison BUDGET_MS=5 PERF_MARGIN_PCT=25 \
  PERF_RESULTS=artifacts/perf-gate-compare-budget.json >/dev/null; then
  rm -rf "$SHIM_DIR"
  gate_fail "perf.sh failed on the absolute budget (12 ms against 5 ms) although the head is within the margin"
fi
rm -rf "$SHIM_DIR"

FORMAT_DIR=""
CS15_DIR=""
SHIPPED_DIR=""
WAIT_DIR=""
SHARD_DIR=""
cleanup() {
  if [ -n "${FORMAT_DIR:-}" ]; then
    rm -rf "$FORMAT_DIR"
  fi
  if [ -n "${CS15_DIR:-}" ]; then
    rm -rf "$CS15_DIR"
  fi
  if [ -n "${SHIPPED_DIR:-}" ]; then
    rm -rf "$SHIPPED_DIR"
  fi
  if [ -n "${WAIT_DIR:-}" ]; then
    rm -rf "$WAIT_DIR"
  fi
  if [ -n "${SHARD_DIR:-}" ]; then
    rm -rf "$SHARD_DIR"
  fi
}
# Route signals into a plain exit so a killed run still fires the EXIT trap.
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# Stale scratch sweep: a hard-killed run can leave a .gate-* dir in the repo
# root; remove ones older than 4 hours (a live run never lasts that long).
find "${SCRIPT_DIR}/.." -maxdepth 1 -type d -name '.gate-*' -mmin +240 -exec rm -rf {} + 2>/dev/null || true

gate_check "formatting gate must fail on an unformatted file"
FORMAT_DIR="$(mktemp -d "${SCRIPT_DIR}/../.gate-format.XXXXXX")"
printf 'class C { void M() { var x = 1; } }\n' >"${FORMAT_DIR}/Unformatted.cs"
if dotnet csharpier check "$FORMAT_DIR" >/dev/null 2>&1; then
  gate_fail "csharpier check passed for an unformatted file"
fi

gate_check "formatting gate must pass on a formatted file"
rm "${FORMAT_DIR}/Unformatted.cs"
printf 'class C\n{\n    void M()\n    {\n        var x = 1;\n    }\n}\n' >"${FORMAT_DIR}/Formatted.cs"
if ! dotnet csharpier check "$FORMAT_DIR" >/dev/null; then
  gate_fail "csharpier check failed for a formatted file"
fi

# C# 15 constructs (#901). The pinned CSharpier (`.config/dotnet-tools.json`,
# `rollForward: false`) is what fixes how union, closed, labeled-jump and
# collection-expression-argument syntax is laid out. A formatter below the pin rejects the
# syntax as a parse error, so the check exits non-zero; pin one sample of each construct
# here, and pin the trip too, so the gate reports this by exit code and not by a diff.
CS15_DIR="$(mktemp -d "${SCRIPT_DIR}/../.gate-cs15.XXXXXX")"
cs15_check() {
  local name="$1"
  local formatted="${CS15_DIR}/${name}.cs"
  if ! dotnet csharpier check "$formatted" >/dev/null; then
    dotnet csharpier check "$formatted" >&2 || true
    gate_fail "the pinned CSharpier cannot format the C# 15 ${name} construct"
  fi
  mkdir -p "${CS15_DIR}/unformatted"
  sed 's/^/    /' "$formatted" >"${CS15_DIR}/unformatted/${name}.cs"
  if dotnet csharpier check "${CS15_DIR}/unformatted/${name}.cs" >/dev/null 2>&1; then
    gate_fail "csharpier check passed for an unformatted C# 15 ${name} file"
  fi
}

cat >"${CS15_DIR}/union.cs" <<'CSHARP'
public union Pet(Cat, Dog);

public sealed record Cat(string Name);

public sealed record Dog(string Name);
CSHARP

cat >"${CS15_DIR}/closed.cs" <<'CSHARP'
public closed class Shape
{
    public string Name { get; init; } = "";
}
CSHARP

cat >"${CS15_DIR}/labeled-jump.cs" <<'CSHARP'
public static class Loops
{
    public static int Sum(int[][] rows)
    {
        var total = 0;
        rows:
        foreach (var row in rows)
        {
            foreach (var value in row)
            {
                if (value < 0)
                {
                    continue rows;
                }

                total += value;
            }
        }

        return total;
    }
}
CSHARP

cat >"${CS15_DIR}/collection-expression-arguments.cs" <<'CSHARP'
public static class Build
{
    public static int[] Make(int size) => [with(capacity: size), 1, 2, 3];
}
CSHARP

gate_check "formatting gate must pass on the C# 15 constructs and trip on their unformatted copies"
for cs15_name in union closed labeled-jump collection-expression-arguments; do
  cs15_check "$cs15_name"
done

gate_check "shipped-API gate must fail for an uncommitted Shipped change"
SHIPPED_DIR="$(mktemp -d "${SCRIPT_DIR}/../.gate-shipped.XXXXXX")"
git -C "$SHIPPED_DIR" init -q
git -C "$SHIPPED_DIR" branch -m main
git -C "$SHIPPED_DIR" config user.name "gate-tests"
git -C "$SHIPPED_DIR" config user.email "gate-tests@example.invalid"
mkdir -p "${SHIPPED_DIR}/src/P"
printf '#nullable enable\n' >"${SHIPPED_DIR}/src/P/PublicAPI.Shipped.txt"
git -C "$SHIPPED_DIR" add -A
git -C "$SHIPPED_DIR" commit -qm "base"
git -C "$SHIPPED_DIR" checkout -qb change
printf 'P.Type\n' >>"${SHIPPED_DIR}/src/P/PublicAPI.Shipped.txt"
if (cd "$SHIPPED_DIR" && . "${SCRIPT_DIR}/lib.sh" && check_shipped_api_unchanged) >/dev/null 2>&1; then
  gate_fail "shipped-API gate passed for an uncommitted Shipped change"
fi

gate_check "shipped-API gate must fail for a committed Shipped change on a branch"
git -C "$SHIPPED_DIR" add -A
git -C "$SHIPPED_DIR" commit -qm "change"
if (cd "$SHIPPED_DIR" && . "${SCRIPT_DIR}/lib.sh" && check_shipped_api_unchanged) >/dev/null 2>&1; then
  gate_fail "shipped-API gate passed for a committed Shipped change on a branch"
fi

gate_check "shipped-API gate must fail for a deleted Shipped file"
git -C "$SHIPPED_DIR" checkout -- src/P/PublicAPI.Shipped.txt
git -C "$SHIPPED_DIR" rm -q src/P/PublicAPI.Shipped.txt
git -C "$SHIPPED_DIR" commit -qm "delete shipped"
if (cd "$SHIPPED_DIR" && . "${SCRIPT_DIR}/lib.sh" && check_shipped_api_unchanged) >/dev/null 2>&1; then
  gate_fail "shipped-API gate passed for a deleted Shipped file"
fi

gate_check "shipped-API gate must pass for a newly added tracking file"
git -C "$SHIPPED_DIR" checkout -q main
git -C "$SHIPPED_DIR" checkout -qb bootstrap
mkdir -p "${SHIPPED_DIR}/src/P2"
printf '#nullable enable\n' >"${SHIPPED_DIR}/src/P2/PublicAPI.Shipped.txt"
git -C "$SHIPPED_DIR" add -A
git -C "$SHIPPED_DIR" commit -qm bootstrap
if ! (cd "$SHIPPED_DIR" && . "${SCRIPT_DIR}/lib.sh" && check_shipped_api_unchanged) >/dev/null; then
  gate_fail "shipped-API gate failed for a newly added tracking file"
fi

gate_check "shipped-API gate must pass on a clean main tree"
git -C "$SHIPPED_DIR" checkout -q main
if ! (cd "$SHIPPED_DIR" && . "${SCRIPT_DIR}/lib.sh" && check_shipped_api_unchanged) >/dev/null; then
  gate_fail "shipped-API gate failed on a clean main tree"
fi

gate_check "wait-for-nuget.sh must wait for a version the fixture feed indexes late"
# A file:// URL is read by curl, which may be the native build: on Windows an MSYS path (/tmp/...)
# is not a path it can open, so every fixture URL is written the way Windows sees it.
fixture_url() {
  if command -v cygpath >/dev/null 2>&1; then
    printf 'file://%s\n' "$(cygpath -m "$1")"
  else
    printf 'file://%s\n' "$1"
  fi
}
wait_for_nuget="${SCRIPT_DIR}/wait-for-nuget.sh"
WAIT_DIR="$(mktemp -d)"
fc="${WAIT_DIR}/flatcontainer"
reg="${WAIT_DIR}/registration"
fixture_id="lunate.fixture.pkg"
fc_url="$(fixture_url "$fc")"
reg_url="$(fixture_url "$reg")"
mkdir -p "${fc}/${fixture_id}" "${reg}/${fixture_id}"
# The feed starts with an older version only: index, content and registration page all lack the
# version the run asks for.
printf '{"versions":["0.1.0"]}\n' >"${fc}/${fixture_id}/index.json"
printf '{"items":[{"@id":"%s/%s/page1.json","items":[{"catalogEntry":{"version":"0.1.0"}}]},' \
  "$reg_url" "$fixture_id" >"${reg}/${fixture_id}/index.json"
printf '{"@id":"%s/%s/page2.json","@type":"catalog:CatalogPage"}]}\n' \
  "$reg_url" "$fixture_id" >>"${reg}/${fixture_id}/index.json"
printf '{"items":[{"catalogEntry":{"version":"0.1.0"}}]}\n' >"${reg}/${fixture_id}/page2.json"
# The version appears while the script polls — index, then content, then the linked registration
# page — which is how nuget.org indexes a fresh push.
(
  sleep 2
  printf '{"versions":["0.1.0","0.2.0"]}\n' >"${fc}/${fixture_id}/index.json"
  mkdir -p "${fc}/${fixture_id}/0.2.0"
  printf 'nupkg\n' >"${fc}/${fixture_id}/0.2.0/${fixture_id}.0.2.0.nupkg"
  printf '{"items":[{"catalogEntry":{"version":"0.1.0"}},{"catalogEntry":{"version":"0.2.0"}}]}\n' \
    >"${reg}/${fixture_id}/page2.json"
) &
indexer=$!
wait_log="${WAIT_DIR}/wait.log"
wait_rc=0
bash "$wait_for_nuget" --package Lunate.Fixture.Pkg --version 0.2.0 \
  --budget-seconds 30 --interval-seconds 1 \
  --flatcontainer-base "$fc_url" --registration-base "$reg_url" >"$wait_log" 2>&1 || wait_rc=$?
wait "$indexer"
if [ "$wait_rc" -ne 0 ]; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh gave up on a version the feed indexed mid-budget"
fi
if ! grep -q 'not listed yet after' "$wait_log"; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh reported no wait, so the fixture was already indexed"
fi
if ! grep -q 'lists Lunate.Fixture.Pkg 0.2.0 after' "$wait_log"; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh does not name the package and version it waited for"
fi
if ! grep -q 'registration .*3 version(s) across 1 linked page(s)' "$wait_log"; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh did not read the linked registration page"
fi

gate_check "wait-for-nuget.sh must fail naming the feed state when the version never appears"
printf '{"versions":["0.1.0"]}\n' >"${fc}/${fixture_id}/index.json"
wait_rc=0
bash "$wait_for_nuget" --package Lunate.Fixture.Pkg --version 0.3.0 \
  --budget-seconds 3 --interval-seconds 1 \
  --flatcontainer-base "$fc_url" --registration-base "$reg_url" >"$wait_log" 2>&1 || wait_rc=$?
if [ "$wait_rc" -eq 0 ]; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh passed although the feed never listed the version"
fi
for expected in 'did not list Lunate.Fixture.Pkg 0.3.0 within 3s' '0.3.0 absent' \
  'not checked (the index does not list the version)'; do
  if ! grep -qF "$expected" "$wait_log"; then
    cat "$wait_log" >&2
    gate_fail "wait-for-nuget.sh budget report does not name '$expected'"
  fi
done

gate_check "wait-for-nuget.sh must not pass a listed version whose content is missing"
printf '{"versions":["0.1.0","0.4.0"]}\n' >"${fc}/${fixture_id}/index.json"
wait_rc=0
bash "$wait_for_nuget" --package Lunate.Fixture.Pkg --version 0.4.0 \
  --budget-seconds 3 --interval-seconds 1 \
  --flatcontainer-base "$fc_url" --registration-base "$reg_url" >"$wait_log" 2>&1 || wait_rc=$?
if [ "$wait_rc" -eq 0 ]; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh passed although the .nupkg was not downloadable"
fi
if ! grep -qF 'the .nupkg is not downloadable' "$wait_log"; then
  cat "$wait_log" >&2
  gate_fail "wait-for-nuget.sh budget report does not name the missing content"
fi
rm -rf "$WAIT_DIR"
WAIT_DIR=""

gate_check "check-package-metadata.sh self-test must pass"
if ! bash "${SCRIPT_DIR}/check-package-metadata.sh" --self-test >/dev/null; then
  gate_fail "check-package-metadata.sh accepted or misreported an incomplete package"
fi

gate_check "the shard spec parser must accept i/n and reject junk, zero and out-of-range"
. "${SCRIPT_DIR}/test-parallel.sh"
shard_got="$(shard_spec_parse '2/4')"
shard_i="${shard_got%% *}"
shard_n="${shard_got#* }"
if [ "$shard_i" != "2" ] || [ "$shard_n" != "4" ]; then
  gate_fail "shard_spec_parse '2/4' parsed as '$shard_got'"
fi
for shard_bad in '2' '1/0' '0/2' '3/2' '4/2' 'a/2' '1/a' '1//2' '1/2/3' '' '  1/2'; do
  if shard_spec_parse "$shard_bad" >/dev/null 2>&1; then
    gate_fail "shard_spec_parse accepted '$shard_bad'"
  fi
done

# The indices 1..n, one per line, for the checks below to loop over. Pure bash on purpose: the macOS
# runner ships no `seq` (it is GNU coreutils), and a `for i in $(seq 1 n)` whose command is missing
# runs zero times instead of failing, so the partition checks compared empty lists and the gate went
# red on a platform whose partition was right (#1056). The loop must not need an external tool.
shard_indices() {
  local index
  for ((index = 1; index <= $1; index++)); do
    printf '%s\n' "$index"
  done
}

# One shard's slice of the real lunate.slnx for one culture pass, from the recorded weight table.
shard_slice() {
  SHARD_I="$1" SHARD_N="$2" verify_shard_projects "${3:-default}"
}

# One shard's predicted wall time, in the table's seconds, including shard 1's non-test pre-load.
shard_load() {
  SHARD_I="$1" SHARD_N="$2" verify_shard_loads | sed -n "s/^$1$(printf '\t')//p"
}

# Prints "<shard> <load> <lane total>" for the first shard over a third of its lane, nothing when every
# shard is within it. The real table and the fixture below go through this one function, so the
# self-test proves the arithmetic the gate enforces.
shard_over_a_third() {
  local shard_count="$1" shard_index total=0 load
  for shard_index in $(shard_indices "$shard_count"); do
    total=$((total + $(shard_load "$shard_index" "$shard_count")))
  done
  for shard_index in $(shard_indices "$shard_count"); do
    load="$(shard_load "$shard_index" "$shard_count")"
    if [ $((load * 3)) -gt "$total" ]; then
      printf '%s %s %s\n' "$shard_index" "$load" "$total"
      return 0
    fi
  done
  return 0
}

# The partition the weight rule replaced: sorted project p belongs to shard (p % n) + 1, and both
# culture passes ran over the shard's whole project list, so its recorded weight is twice each
# project's plus shard 1's pre-load. Kept only to report the weight partition's before/after (#789).
shard_position_load() {
  local shard_index="$1" shard_count="$2" index=0 load=0 project
  while IFS= read -r project; do
    if [ $((index % shard_count)) -eq $((shard_index - 1)) ]; then
      load=$((load + 2 * $(verify_shard_weight "$project")))
    fi
    index=$((index + 1))
  done < <(verify_test_projects)
  if [ "$shard_index" -eq 1 ]; then
    load=$((load + $(verify_shard_primary_weight)))
  fi
  printf '%s\n' "$load"
}

# The busiest shard's recorded weight at one shard count, through a load function.
shard_pole() {
  local load_fn="$1" shard_count="$2" shard_index load pole=0
  for shard_index in $(shard_indices "$shard_count"); do
    load="$("$load_fn" "$shard_index" "$shard_count")"
    if [ "$load" -gt "$pole" ]; then
      pole="$load"
    fi
  done
  printf '%s\n' "$pole"
}

# A shard's wall time as the table predicts it: the two culture passes run back to back, and within a
# pass the test platform starts every module at once, so the pass costs its heaviest project, paid
# twice because both passes stay in the project's own shard; shard 1 adds its non-test pre-load. The
# position partition paid the same twice but parked a heavy project beside light ones, so its heaviest
# project was heavier; reported, not enforced (#789).
shard_wall() {
  local shard_index="$1" shard_count="$2" pass project shard weight wall=0
  local heaviest_default=0 heaviest_deat=0
  while IFS="$VERIFY_SHARD_TAB" read -r pass project shard; do
    [ "$shard" = "$shard_index" ] || continue
    weight="$(verify_shard_weight "$project")"
    case "$pass" in
      default) [ "$weight" -gt "$heaviest_default" ] && heaviest_default="$weight" ;;
      de-at) [ "$weight" -gt "$heaviest_deat" ] && heaviest_deat="$weight" ;;
    esac
  done < <(SHARD_I=1 SHARD_N="$shard_count" verify_shard_plan)
  if [ "$shard_index" -eq 1 ]; then
    wall="$(verify_shard_primary_weight)"
  fi
  wall=$((wall + heaviest_default + heaviest_deat))
  printf '%s\n' "$wall"
}

# The wall time the position partition produced the same way: both passes ran over the shard's whole
# project list, so its heaviest unit is paid twice.
shard_position_wall() {
  local shard_index="$1" shard_count="$2" index=0 heaviest=0 project weight wall
  while IFS= read -r project; do
    if [ $((index % shard_count)) -eq $((shard_index - 1)) ]; then
      weight="$(verify_shard_weight "$project")"
      if [ "$weight" -gt "$heaviest" ]; then
        heaviest="$weight"
      fi
    fi
    index=$((index + 1))
  done < <(verify_test_projects)
  wall=$((2 * heaviest))
  if [ "$shard_index" -eq 1 ]; then
    wall=$((wall + $(verify_shard_primary_weight)))
  fi
  printf '%s\n' "$wall"
}

# The shard count each verify lane runs, as "<os><TAB><count>", read from the workflow's leg lines
# and the variable each one passes: Ubuntu and Windows pass the dispatch's count (whose fallback is
# the dispatch input's default), macOS passes its own cap. Fails when a lane passes a variable this
# gate does not know, so a lane cannot be given a count the balance check never sees.
shard_lane_counts() {
  local workflow="$1" dispatch macos_cap os variable count
  dispatch="$(grep -oE "verify_shard_count \|\| '[0-9]+'" "$workflow" | head -n 1 | grep -oE '[0-9]+' || true)"
  macos_cap="$(grep -oE 'macos_shards=\$\(\(SHARDS < [0-9]+ \? SHARDS : [0-9]+\)\)' "$workflow" |
    head -n 1 | grep -oE ': [0-9]+\)' | grep -oE '[0-9]+' || true)"
  case "$dispatch" in
    "" | *[!0-9]*) return 1 ;;
  esac
  case "$macos_cap" in
    "" | *[!0-9]*) return 1 ;;
  esac
  while read -r os variable; do
    variable="${variable%\"}"
    variable="${variable#\"}"
    case "$variable" in
      '${SHARDS}') count="$dispatch" ;;
      '${macos_shards}') count="$macos_cap" ;;
      *) return 1 ;;
    esac
    printf '%s\t%s\n' "$os" "$count"
  done < <(grep -E '^ +leg [a-z-]+-latest ' "$workflow" | awk '{ print $2, $6 }' | LC_ALL=C sort -u)
}

# Why the lanes' shard counts are not the ones the card asks for; nothing when both are right.
# Ubuntu and Windows need the dispatch's count, four at the default, because the card's third is not
# attainable below it; macOS keeps its two-shard cap, where the card asks for the best wall time
# within two shards instead (#789).
shard_lane_count_problem() {
  local lane_count="$1" macos_count="$2"
  case "$lane_count" in
    "" | *[!0-9]*) printf 'the Ubuntu and Windows shard count is unreadable (%s)\n' "$lane_count"; return 0 ;;
  esac
  if [ "$lane_count" -lt 4 ]; then
    printf 'the Ubuntu and Windows lanes run %s shards; the third needs four, because two always leave one shard carrying at least half the lane\n' "$lane_count"
    return 0
  fi
  if [ "$macos_count" != "2" ]; then
    printf 'the macOS lane runs %s shards; the card keeps its two-shard cap and asks for the best wall time within two\n' "$macos_count"
    return 0
  fi
  return 0
}

# The macOS runner has no `seq`, so a loop that shells out to it is a macOS-only failure that no
# Ubuntu or Windows leg can see (#1056). Pin the portable form here instead: a `seq` that cannot run
# sits first in PATH, and the index loop the checks above use must still print its indices.
gate_check "the shard checks must loop without an external tool, which the macOS runner does not ship"
NOSEQ_DIR="$(mktemp -d "${SCRIPT_DIR}/../.gate-noseq.XXXXXX")"
printf '#!/bin/sh\nexit 127\n' >"${NOSEQ_DIR}/seq"
chmod +x "${NOSEQ_DIR}/seq"
noseq_indices="$(PATH="${NOSEQ_DIR}:$PATH" shard_indices 4 | tr '\n' ' ')"
rm -rf "$NOSEQ_DIR"
if [ "$noseq_indices" != "1 2 3 4 " ]; then
  gate_fail "shard_indices 4 printed '${noseq_indices}' while an unusable seq sat first in PATH, so a shard check depends on a tool the macOS runner does not have"
fi

gate_check "the project list must one-to-one match the solution's test projects"
partition_all="$(LC_ALL=C sort < <(verify_test_projects))"
partition_count="$(printf '%s\n' "$partition_all" | wc -l | tr -d ' ')"
if [ "$partition_count" -eq 0 ] || [ "$partition_count" -ne "$(grep -o 'Tests\.csproj' lunate.slnx | wc -l | tr -d ' ')" ]; then
  gate_fail "verify_test_projects reads $partition_count projects; lunate.slnx has $(grep -o 'Tests\.csproj' lunate.slnx | wc -l | tr -d ' ') (post-#179 extraction regression?)"
fi

gate_check "no weight row may name a test project the solution does not have"
stale_rows="$(verify_shard_stale_rows)"
if [ -n "$stale_rows" ]; then
  gate_fail "scripts/verify-shard-weights.tsv names projects lunate.slnx no longer has:
${stale_rows}
Refresh it with: scripts/shard-weights.sh weights --from <dir of verify-timing artifacts> --out scripts/verify-shard-weights.tsv"
fi

# The lanes this gate checks: the lane-agnostic scope plus every lane the table records rows for, on
# whatever machine the gate runs on. A Windows shard can only be judged by a check that evaluates the
# Windows rows, and the gate runs on every lane's shard 1, so each leg proves every lane (#1064). `-`
# stands for the lane-agnostic scope because an empty word disappears from a `for` list.
SHARD_CHECK_LANES="-"
while IFS= read -r shard_lane_one; do
  [ -n "$shard_lane_one" ] || continue
  SHARD_CHECK_LANES="${SHARD_CHECK_LANES} ${shard_lane_one}"
done <<EOF
$(verify_shard_lanes | LC_ALL=C sort -u)
EOF

# Names the lane a failure is about: `the lane-agnostic scope`, or the RID the rows belong to. `-` is
# the sentinel `shard_lane_scope` maps to the lane-agnostic scope, so it reads as that scope here too.
shard_lane_label() {
  if [ -n "$1" ] && [ "$1" != "-" ]; then printf '%s lane' "$1"; else printf 'the lane-agnostic scope'; fi
}

# Sets the partition's lane; `-` reads the lane-agnostic rows.
shard_lane_scope() {
  if [ "$1" = "-" ]; then
    VERIFY_SHARD_RID=""
  else
    VERIFY_SHARD_RID="$1"
  fi
}

gate_check "every lane the table records must carry a recorded non-test pre-load"
if ! grep -Eq '^#primary[[:space:]]+[0-9]+$' "${SCRIPT_DIR}/verify-shard-weights.tsv"; then
  gate_fail "scripts/verify-shard-weights.tsv has no #primary row; shard 1's publish, budgets and roundtrips would be planned as free on every lane that has no row of its own"
fi
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  if [ "$(verify_shard_primary_weight)" -le 0 ]; then
    gate_fail "$(shard_lane_label "$shard_lane") has no recorded non-test pre-load; its shard 1 would plan the publish, budgets and roundtrips as free"
  fi
done

gate_check "every culture pass must be partitioned, and every shard must own a unit, at 1 to 4 shards"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  for shard_count in 1 2 3 4; do
    for shard_pass in default de-at; do
      shard_units_all=""
      for shard_index in $(shard_indices "$shard_count"); do
        shard_slice_one="$(shard_slice "$shard_index" "$shard_count" "$shard_pass")"
        if [ -z "$shard_slice_one" ]; then
          gate_fail "shard ${shard_index}/${shard_count} owns zero test projects in the ${shard_pass} pass on $(shard_lane_label "$shard_lane")"
        fi
        shard_units_all="${shard_units_all}${shard_slice_one}"$'\n'
      done
      shard_union="$(printf '%s' "$shard_units_all" | grep -v '^$' | LC_ALL=C sort)"
      if [ "$shard_union" != "$partition_all" ]; then
        diff <(printf '%s\n' "$shard_union") <(printf '%s\n' "$partition_all") | head -20 >&2 || true
        gate_fail "shards 1/${shard_count}..${shard_count}/${shard_count} of the ${shard_pass} pass do not partition the test projects on $(shard_lane_label "$shard_lane")"
      fi
      # Equal multisets: the sorted union has exactly one line per project, so no project is in two
      # shards and none is missing.
      if [ "$(printf '%s\n' "$shard_union" | grep -c .)" -ne "$partition_count" ]; then
        gate_fail "shards 1/${shard_count} of the ${shard_pass} pass assign a project twice on $(shard_lane_label "$shard_lane")"
      fi
    done
  done
done

gate_check "every test project must be in exactly one shard, with both culture passes together"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  for shard_count in 1 2 3 4; do
    split_projects="$(SHARD_I=1 SHARD_N="$shard_count" verify_shard_plan | awk -F'\t' '
      { if (!($2 in first)) { first[$2] = $3 } else if (first[$2] != $3) { print $2 } }
    ')"
    if [ -n "$split_projects" ]; then
      gate_fail "at ${shard_count} shards these projects are not in exactly one shard on $(shard_lane_label "$shard_lane"): $(printf '%s' "$split_projects" | tr '\n' ' ')"
    fi
  done
done

gate_check "the partition must be byte-identical across calls"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  shard_plan_once="$(SHARD_I=1 SHARD_N=4 verify_shard_plan)"
  shard_plan_twice="$(SHARD_I=1 SHARD_N=4 verify_shard_plan)"
  if [ "$shard_plan_once" != "$shard_plan_twice" ]; then
    gate_fail "the four-shard plan is not deterministic on $(shard_lane_label "$shard_lane")"
  fi
done

# The third is the Ubuntu and Windows lanes' rule: they run the dispatch's shard count. macOS keeps
# the card's two-shard cap, where no partition can hold the third (two shards always leave one
# carrying at least half the lane), and its acceptance is the best wall time within two shards (#789).
# The gate reads every lane's count out of the workflow and checks each against its own rule.
WORKFLOW="${SCRIPT_DIR}/../.github/workflows/ci.yml"
lane_counts="$(shard_lane_counts "$WORKFLOW")"
if [ -z "$lane_counts" ]; then
  gate_fail "the verify lanes' shard counts are unreadable from .github/workflows/ci.yml (expected Ubuntu and Windows on \"\${SHARDS}\" and macOS on \"\${macos_shards}\")"
fi
lane_shard_count="$(printf '%s\n' "$lane_counts" | awk -F'\t' '$1 == "ubuntu-latest" { print $2 }')"
windows_shard_count="$(printf '%s\n' "$lane_counts" | awk -F'\t' '$1 == "windows-latest" { print $2 }')"
macos_shard_count="$(printf '%s\n' "$lane_counts" | awk -F'\t' '$1 == "macos-latest" { print $2 }')"
if [ "$lane_shard_count" != "$windows_shard_count" ]; then
  gate_fail "Ubuntu runs ${lane_shard_count} verify shards and Windows ${windows_shard_count}; the same partition has to be checked on both"
fi
lane_count_problem="$(shard_lane_count_problem "$lane_shard_count" "$macos_shard_count")"
if [ -n "$lane_count_problem" ]; then
  gate_fail "$lane_count_problem"
fi
if ! grep -Fq "default: \"${lane_shard_count}\"" "$WORKFLOW"; then
  gate_fail "the dispatch input's default and the Ubuntu and Windows fallback count disagree (${lane_shard_count})"
fi

# Fails when the Ubuntu and Windows lanes' own count cannot meet the card's third: two shards always
# leave one carrying half the lane, and only the count the matrix runs is worth checking, because a
# manual dispatch that picks a smaller count is a baseline measurement. Each checked scope is the lane
# it is named after, so the Windows rows are held to the third with the Windows pre-load in shard 1
# rather than to the lane-agnostic projection (#1064). The macOS lane is not held to the third: it runs
# two shards, where no partition can meet it, and its own comparison below is its acceptance.
gate_check "no shard may carry more than a third of its lane's recorded weight on the Ubuntu and Windows lanes' count (${lane_shard_count})"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  if [ "$shard_lane" = "osx-arm64" ]; then
    printf 'gate-tests: the osx-arm64 lane records its own rows; its acceptance is the two-shard comparison below, not the third\n'
    continue
  fi
  lane_total=0
  shard_loads=""
  for shard_index in $(shard_indices "$lane_shard_count"); do
    shard_load_one="$(shard_load "$shard_index" "$lane_shard_count")"
    shard_loads="${shard_loads}${shard_index}:${shard_load_one}s "
    lane_total=$((lane_total + shard_load_one))
  done
  if [ "$lane_total" -le 0 ]; then
    gate_fail "the recorded weight of $(shard_lane_label "$shard_lane") is $lane_total s - scripts/verify-shard-weights.tsv carries no weights for it"
  fi
  printf 'gate-tests: %s at %s shards: %spole %ss of %ss; wall pole %ss, position wall pole %ss\n' \
    "$(shard_lane_label "$shard_lane")" "$lane_shard_count" "$shard_loads" \
    "$(shard_pole shard_load "$lane_shard_count")" "$lane_total" \
    "$(shard_pole shard_wall "$lane_shard_count")" "$(shard_pole shard_position_wall "$lane_shard_count")"
  shard_over="$(shard_over_a_third "$lane_shard_count")"
  if [ -n "$shard_over" ]; then
    lane_label="$(shard_lane_label "$shard_lane")"
    gate_fail "shard $(printf '%s' "$shard_over" | cut -d' ' -f1)/${lane_shard_count} carries $(printf '%s' "$shard_over" | cut -d' ' -f2)s of ${lane_label}'s $(printf '%s' "$shard_over" | cut -d' ' -f3)s, over a third (${shard_loads})"
  fi
done

# A lane-scoped row is only meaningful for a lane the matrix runs: a renamed RID's rows would otherwise
# sit in the table unread while the lane they belonged to partitions from the fallback. The check reads
# the table's scoped rows, not the lanes `verify_shard_lanes` reports, because that reader keeps only
# rid-shaped suffixes: a row written `@win/x64` names no lane, no partition consumes it, and it has to
# fail here rather than be skipped as prose (#1064).
gate_check "every lane-scoped row must name a lane the workflow runs"
workflow_rids="$(grep -E '^ +leg [a-z-]+-latest ' "$WORKFLOW" | awk '{ print $3 }' | LC_ALL=C sort -u)"
while IFS="$VERIFY_SHARD_TAB" read -r shard_row_key shard_row_lane; do
  [ -n "$shard_row_key" ] || continue
  gate_fail "scripts/verify-shard-weights.tsv records the row '${shard_row_key}', whose lane '${shard_row_lane}' is not a lane a verify leg of .github/workflows/ci.yml runs (the legs run: $(printf '%s' "$workflow_rids" | tr '\n' ' ')); a lane-scoped row is <project>@<rid> or #primary@<rid>, and no partition reads this row"
done <<EOF
$(verify_shard_lane_problems "$workflow_rids")
EOF

# The lane-agnostic rows are the recorded reference measurement the macOS comparison is made against, so
# that section reads them whatever lane this leg partitions for.
shard_lane_scope "-"

# macOS keeps the card's two-shard cap. Its acceptance is the best wall time within two shards, so the
# gate reports the recorded before/after and requires the weight partition to be no heavier than the
# position partition it replaced; the longest-processing-time bound below covers the rest.
gate_check "macOS keeps its two-shard cap (${macos_shard_count}) and its weight partition must be no heavier than the position one"
macos_total=0
macos_loads=""
for shard_index in $(shard_indices "$macos_shard_count"); do
  shard_load_one="$(shard_load "$shard_index" "$macos_shard_count")"
  macos_loads="${macos_loads}${shard_index}:${shard_load_one}s "
  macos_total=$((macos_total + shard_load_one))
done
if [ "$macos_total" -le 0 ]; then
  gate_fail "the macOS lane's recorded weight is $macos_total s - scripts/verify-shard-weights.tsv carries no weights"
fi
macos_pole="$(shard_pole shard_load "$macos_shard_count")"
macos_position_pole="$(shard_pole shard_position_load "$macos_shard_count")"
macos_wall_pole="$(shard_pole shard_wall "$macos_shard_count")"
macos_position_wall_pole="$(shard_pole shard_position_wall "$macos_shard_count")"
printf 'gate-tests: macOS at %s shards: %spole %ss of %ss (%s%%), position pole %ss (%s%%); wall pole %ss, position wall pole %ss\n' \
  "$macos_shard_count" "$macos_loads" \
  "$macos_pole" "$macos_total" "$(awk -v p="$macos_pole" -v t="$macos_total" 'BEGIN { printf "%.1f", 100 * p / t }')" \
  "$macos_position_pole" "$(awk -v p="$macos_position_pole" -v t="$macos_total" 'BEGIN { printf "%.1f", 100 * p / t }')" \
  "$macos_wall_pole" "$macos_position_wall_pole"
if [ "$macos_pole" -gt "$macos_position_pole" ]; then
  gate_fail "macOS's weight partition carries ${macos_pole}s at two shards, heavier than the position partition's ${macos_position_pole}s"
fi
if [ "$macos_wall_pole" -gt "$macos_position_wall_pole" ]; then
  gate_fail "macOS's weight partition costs ${macos_wall_pole}s at two shards, more than the position partition's ${macos_position_wall_pole}s"
fi

# LPT's guarantee is relative to the optimum, and no partition can beat the heavier of the lane's
# fair share and its heaviest project. At four shards the recorded table has such a project
# (Lunate.Extensibility.Testing.Tests alone is heavier than a quarter of the lane), so the bound uses
# that lower bound instead of pretending the fair share is attainable. Every lane is held to it: its
# own pre-load and its own rows decide the largest job, and the bound is a property of the partition
# rule, not of one lane's numbers.
gate_check "every shard count must stay within the longest-processing-time bound"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  for shard_count in 1 2 3 4; do
    lane_total=0
    for shard_index in $(shard_indices "$shard_count"); do
      lane_total=$((lane_total + $(shard_load "$shard_index" "$shard_count")))
    done
    largest_job="$(verify_shard_primary_weight)"
    while IFS= read -r shard_project; do
      shard_weight_one="$(verify_shard_weight "$shard_project")"
      shard_job=$((2 * shard_weight_one))
      if [ "$shard_job" -gt "$largest_job" ]; then
        largest_job="$shard_job"
      fi
    done < <(verify_test_projects)
    fair_share=$(((lane_total + shard_count - 1) / shard_count))
    if [ "$fair_share" -gt "$largest_job" ]; then
      largest_job="$fair_share"
    fi
    for shard_index in $(shard_indices "$shard_count"); do
      shard_load_one="$(shard_load "$shard_index" "$shard_count")"
      if [ $((shard_load_one * 3 * shard_count)) -gt $((largest_job * (4 * shard_count - 1))) ]; then
        lane_label="$(shard_lane_label "$shard_lane")"
        gate_fail "shard ${shard_index}/${shard_count} carries ${shard_load_one}s of ${lane_label}'s ${lane_total}s, beyond the longest-processing-time bound (${largest_job}s lower bound on the optimum)"
      fi
    done
  done
done

gate_check "the heaviest project must be planned as one project, not one unit per culture pass"
for shard_lane in $SHARD_CHECK_LANES; do
  shard_lane_scope "$shard_lane"
  heaviest_project=""
  heaviest_weight=0
  while IFS= read -r shard_project; do
    shard_weight_one="$(verify_shard_weight "$shard_project")"
    if [ "$shard_weight_one" -gt "$heaviest_weight" ]; then
      heaviest_weight="$shard_weight_one"
      heaviest_project="$shard_project"
    fi
  done < <(verify_test_projects)
  if [ -n "$heaviest_project" ]; then
    heaviest_units="$(SHARD_I=1 SHARD_N="$lane_shard_count" verify_shard_plan |
      awk -F'\t' -v project="$heaviest_project" '$2 == project { print }' | grep -c . || true)"
    heaviest_shards="$(SHARD_I=1 SHARD_N="$lane_shard_count" verify_shard_plan |
      awk -F'\t' -v project="$heaviest_project" '$2 == project { print $3 }' | LC_ALL=C sort -u | grep -c . || true)"
    if [ "$heaviest_units" -ne 2 ] || [ "$heaviest_shards" -ne 1 ]; then
      gate_fail "the heaviest project $heaviest_project (${heaviest_weight}s a pass) has ${heaviest_units} unit(s) in ${heaviest_shards} shard(s) at ${lane_shard_count} shards on $(shard_lane_label "$shard_lane"), not one project in one shard"
    fi
  fi
done

gate_check "a project with no weight row must be partitioned at the default weight, not dropped"
shard_lane_scope "-"
SHARD_DIR="$(mktemp -d "${SCRIPT_DIR}/../.gate-shard.XXXXXX")"
printf '#primary\t0\ntests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj\t7\n' >"${SHARD_DIR}/partial.tsv"
defaulted_weight="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/partial.tsv" verify_shard_weight tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj)"
if [ "$defaulted_weight" != "$VERIFY_SHARD_DEFAULT_WEIGHT" ]; then
  gate_fail "a project without a row weighs ${defaulted_weight}s instead of the default ${VERIFY_SHARD_DEFAULT_WEIGHT}s"
fi
defaulted_units="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/partial.tsv" SHARD_I=1 SHARD_N=4 verify_shard_plan | grep -c . || true)"
if [ "$defaulted_units" -ne $((partition_count * 2)) ]; then
  gate_fail "a partial weight table planned $defaulted_units units for $((partition_count * 2)) expected"
fi
if [ ! -f "${SCRIPT_DIR}/verify-shard-weights.tsv" ]; then
  gate_fail "scripts/verify-shard-weights.tsv is missing; the partition would fall back to the default weight for every project"
fi

gate_check "a weight row naming a project the solution does not have is reported as stale"
printf '#primary\t0\ntests/Lunate.Gone.Tests/Lunate.Gone.Tests.csproj\t42\ntests/Lunate.Gone.Tests/Lunate.Gone.Tests.csproj@win-x64\t42\n' \
  >"${SHARD_DIR}/stale.tsv"
for stale_lane in "" win-x64; do
  if [ -z "$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/stale.tsv" VERIFY_SHARD_RID="$stale_lane" verify_shard_stale_rows)" ]; then
    gate_fail "a weight row naming a project lunate.slnx does not have was not reported as stale on $(shard_lane_label "$stale_lane")"
  fi
done
if ! VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/stale.tsv" verify_shard_stale_rows | grep -Fq 'Lunate.Gone.Tests.csproj@win-x64'; then
  gate_fail "a lane-scoped stale row was not reported as written, so the reader cannot see which lane's row to drop"
fi

# A scoped row whose lane is malformed names no lane a partition reads, and a row for a rid-shaped lane no
# leg runs is just as unread. Both pass the project check above - the project exists - so the lane check has
# to report them from the row, not from the lanes `verify_shard_lanes` is willing to name (#1064).
gate_check "a lane-scoped row naming no workflow lane must be reported, not skipped"
printf '#primary\t0\ntests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj@win/x64\t7\n' \
  >"${SHARD_DIR}/malformed-lane.tsv"
if [ -n "$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/malformed-lane.tsv" verify_shard_stale_rows)" ]; then
  gate_fail "the malformed-lane fixture was reported stale, so it does not prove the lane check reads a known project"
fi
malformed_lane_rows="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/malformed-lane.tsv" verify_shard_lane_problems "$workflow_rids")"
if ! printf '%s\n' "$malformed_lane_rows" | grep -Fq 'Lunate.Ai.Tests.csproj@win/x64'; then
  gate_fail "a lane-scoped row written 'tests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj@win/x64' was not reported, so a row naming no workflow lane could pass the gate unread"
fi
printf '#primary\t0\n#primary@win-arm64\t575\n' >"${SHARD_DIR}/unrun-lane.tsv"
if [ -z "$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/unrun-lane.tsv" verify_shard_lane_problems "$workflow_rids")" ]; then
  gate_fail "a lane-scoped row for 'win-arm64' was not reported although no verify leg runs that lane"
fi
printf '#primary\t0\n#primary@win-x64\t575\n' >"${SHARD_DIR}/run-lane.tsv"
if [ -n "$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/run-lane.tsv" verify_shard_lane_problems "$workflow_rids")" ]; then
  gate_fail "a lane-scoped row for 'win-x64' was reported although a verify leg runs that lane"
fi

# A lane with no rows of its own has to partition exactly as the lane-agnostic scope does: that is what
# keeps the Ubuntu and macOS assignments where they were when the Windows lane gets its own rows (#1064).
gate_check "a lane with no rows of its own partitions exactly as the lane-agnostic scope does"
plan_unrecorded_lane="$(VERIFY_SHARD_RID=linux-x64 SHARD_I=1 SHARD_N=4 verify_shard_plan)"
plan_lane_agnostic="$(VERIFY_SHARD_RID= SHARD_I=1 SHARD_N=4 verify_shard_plan)"
if [ -e "${SCRIPT_DIR}/verify-shard-weights.tsv" ] &&
  grep -q '^[^#].*@linux-x64' "${SCRIPT_DIR}/verify-shard-weights.tsv"; then
  gate_fail "scripts/verify-shard-weights.tsv records linux-x64 rows now, so this check no longer proves the fallback; point it at a lane the table does not name"
elif [ "$plan_unrecorded_lane" != "$plan_lane_agnostic" ]; then
  gate_fail "the linux-x64 lane, which the table records no rows for, planned differently from the lane-agnostic scope"
fi

gate_check "the balance check must reject a lane whose pole is a third of it, not wave it through"
# Every project weighs 1 s and the pole weighs 5000 s: the project lands in one shard whatever the
# table says, but its two passes then put that shard over a third of the lane, which no partition can
# fix - the check has to say so rather than report a partition it cannot balance.
{
  printf '#primary\t0\n'
  while IFS= read -r shard_project; do
    if [ "$shard_project" = "tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj" ]; then
      printf 'tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj\t5000\n'
    else
      printf '%s\t1\n' "$shard_project"
    fi
  done < <(verify_test_projects)
} >"${SHARD_DIR}/pole.tsv"
pole_over="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/pole.tsv" shard_over_a_third 4)"
if [ -z "$pole_over" ]; then
  gate_fail "the balance check accepted a lane whose pole is a third of it, so it cannot catch an unbalanced partition"
fi
pole_split="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/pole.tsv" SHARD_I=1 SHARD_N=4 verify_shard_plan |
  awk -F'\t' '$2 == "tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj" { print $3 }' |
  LC_ALL=C sort -u | grep -c . || true)"
if [ "$pole_split" -ne 1 ]; then
  gate_fail "the pole's project was planned into ${pole_split} shard(s), not one"
fi
gate_check "the third is a four-shard property, which is why macOS keeps its two-shard cap and its own acceptance"
# The recorded table at two shards leaves one shard carrying about half the lane. The card does not ask
# macOS for the third; it asks for the best wall time within two shards (#789).
if [ -z "$(shard_over_a_third 2)" ]; then
  gate_fail "the balance check accepted two shards on the recorded table, so the third cannot be why macOS is capped"
fi

gate_check "a lane's own pre-load must be planned on that lane and leave the other lanes byte-identical"
# The recorded table is inside the third with its own pre-load; the same table with a heavier lane-scoped
# pre-load for one lane must fail that lane and only that lane. This is the property the change exists
# for: #1043's table was one lane's measurement and the Windows leg planned 110 s where it spends 575 s,
# which is what left its shard 1 33 s over a third (#1064).
{
  printf '#primary\t0\n'
  printf '#primary@win-x64\t300\n'
  while IFS= read -r shard_project; do
    printf '%s\t1\n' "$shard_project"
  done < <(verify_test_projects)
} >"${SHARD_DIR}/lane.tsv"
lane_over="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane.tsv" VERIFY_SHARD_RID=win-x64 shard_over_a_third 4)"
if [ -z "$lane_over" ]; then
  gate_fail "a lane whose own #primary row is 300 s of a 348 s lane was not reported as over the third, so a lane's own pre-load is not what the check reads"
fi
lane_shared_over="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane.tsv" VERIFY_SHARD_RID= shard_over_a_third 4)"
if [ -n "$lane_shared_over" ]; then
  gate_fail "a lane-scoped pre-load leaked into the lane-agnostic partition: shard $(printf '%s' "$lane_shared_over" | cut -d' ' -f1) is over the third of a lane whose own rows are balanced"
fi
# The lane that owns the row must plan with it, and the lane-agnostic plan must be byte-identical to the
# plan of the table without any lane-scoped row: adding a row for one lane moves that lane and no other.
{
  printf '#primary\t0\n'
  printf '#primary@win-x64\t300\n'
  while IFS= read -r shard_project; do
    if [ "$shard_project" = "tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj" ]; then
      printf 'tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj@win-x64\t900\n'
    fi
    printf '%s\t1\n' "$shard_project"
  done < <(verify_test_projects)
} >"${SHARD_DIR}/lane-rows.tsv"
plan_shared_plain="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane.tsv" VERIFY_SHARD_RID= SHARD_I=1 SHARD_N=4 verify_shard_plan)"
plan_shared_with_lane="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane-rows.tsv" VERIFY_SHARD_RID= SHARD_I=1 SHARD_N=4 verify_shard_plan)"
if [ "$plan_shared_plain" != "$plan_shared_with_lane" ]; then
  gate_fail "a lane-scoped project row moved the lane-agnostic partition, which must be byte-identical to the plan of a table without it"
fi
plan_lane_plain="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane.tsv" VERIFY_SHARD_RID=win-x64 SHARD_I=1 SHARD_N=4 verify_shard_plan)"
plan_lane_own="$(VERIFY_SHARD_WEIGHTS_FILE="${SHARD_DIR}/lane-rows.tsv" VERIFY_SHARD_RID=win-x64 SHARD_I=1 SHARD_N=4 verify_shard_plan)"
if [ "$plan_lane_plain" = "$plan_lane_own" ]; then
  gate_fail "a lane-scoped project row did not move the lane it belongs to, so a lane's own measurement is not what its partition reads"
fi
shard_lane_scope "-"

gate_check "the lane-count reader must resolve both count variables and reject a lane it cannot read"
lane_counts_real="$(shard_lane_counts "$WORKFLOW")"
lane_counts_want="$(printf '%s\t%s\n' macos-latest "$macos_shard_count" ubuntu-latest "$lane_shard_count" windows-latest "$lane_shard_count" | LC_ALL=C sort)"
if [ "$lane_counts_real" != "$lane_counts_want" ]; then
  gate_fail "the lane-count reader does not read the workflow's lanes (got: ${lane_counts_real//$'\n'/; }; expected: ${lane_counts_want//$'\n'/; })"
fi
{
  printf "          SHARDS: \${{ inputs.verify_shard_count || '4' }}\n"
  printf '          macos_shards=$((SHARDS < 3 ? SHARDS : 3))\n'
  printf '          leg ubuntu-latest linux-x64 250 150 "${SHARDS}" ""\n'
  printf '          leg windows-latest win-x64 350 150 "${SHARDS}" ""\n'
  printf '          leg macos-latest osx-arm64 300 150 "${macos_shards}" ""\n'
} >"${SHARD_DIR}/ci-capped.yml"
capped_macos="$(shard_lane_counts "${SHARD_DIR}/ci-capped.yml" | awk -F'\t' '$1 == "macos-latest" { print $2 }')"
if [ "$capped_macos" != "3" ]; then
  gate_fail "the lane-count reader read macOS's cap as '${capped_macos}' instead of 3 on a fixture workflow"
fi
if [ -z "$(shard_lane_count_problem 4 "$capped_macos")" ]; then
  gate_fail "the lane-count check accepted a macOS lane that runs three shards"
fi
if [ -z "$(shard_lane_count_problem 2 2)" ]; then
  gate_fail "the lane-count check accepted two shards on the Ubuntu and Windows lanes, where the third cannot hold"
fi
if [ -n "$(shard_lane_count_problem 4 2)" ]; then
  gate_fail "the lane-count check rejected the card's four Ubuntu/Windows shards and two macOS shards: $(shard_lane_count_problem 4 2)"
fi
{
  printf "          SHARDS: \${{ inputs.verify_shard_count || '4' }}\n"
  printf '          macos_shards=$((SHARDS < 2 ? SHARDS : 2))\n'
  printf '          leg macos-latest osx-arm64 300 150 "${SHARDS_OTHER}" ""\n'
} >"${SHARD_DIR}/ci-unknown.yml"
if [ -n "$(shard_lane_counts "${SHARD_DIR}/ci-unknown.yml")" ]; then
  gate_fail "the lane-count reader accepted a lane whose shard count variable it does not know"
fi

if [ -n "$(shard_over_a_third "$lane_shard_count")" ]; then
  gate_fail "the recorded table's own partition is over a third at ${lane_shard_count} shards, which the check above should have failed on"
fi

gate_check "the shard module expression must be one built-assembly path per culture pass, joined with ';'"
for shard_pass in default de-at; do
  shard_modules_all="$(CONFIGURATION=Release SHARD_I=1 SHARD_N=1 verify_shard_modules "$shard_pass")"
  module_count="$(printf '%s\n' "$shard_modules_all" | tr ';' '\n' | grep -c .)"
  if [ "$module_count" -ne "$partition_count" ]; then
    gate_fail "the 1/1 ${shard_pass} module expression carries $module_count entries for $partition_count projects"
  fi
  case "$shard_modules_all" in
    *"/bin/Release/net11.0/Lunate.Tui.Tests.dll"*) ;;
    *)
      gate_fail "the ${shard_pass} module expression is not a built-assembly path per project: $shard_modules_all"
      ;;
  esac
  shard_modules_repeat="$(CONFIGURATION=Release SHARD_I=1 SHARD_N=1 verify_shard_modules "$shard_pass")"
  if [ "$shard_modules_all" != "$shard_modules_repeat" ]; then
    gate_fail "the ${shard_pass} module expression is not deterministic across calls"
  fi
  module_union_all="$(printf '%s\n' "$shard_modules_all" | tr ';' '\n' | LC_ALL=C sort)"
  for shard_count in 2 4; do
    module_union="$(for shard_index in $(shard_indices "$shard_count"); do
      CONFIGURATION=Release SHARD_I="$shard_index" SHARD_N="$shard_count" verify_shard_modules "$shard_pass" | tr ';' '\n'
    done | LC_ALL=C sort)"
    if [ "$module_union" != "$module_union_all" ]; then
      gate_fail "the ${shard_count}-shard ${shard_pass} module expressions do not cover the solution set"
    fi
  done
done

gate_check "the shard wall-time recorders write the shard, the project and the non-test time"
if ! grep -Fq 'shard-timing.sh' "${SCRIPT_DIR}/verify.sh"; then
  gate_fail "verify.sh does not invoke shard-timing.sh, so no shard records its wall time"
fi
if ! grep -Fq 'shard-weights.sh' "${SCRIPT_DIR}/verify.sh"; then
  gate_fail "verify.sh does not invoke shard-weights.sh, so no run records the per-project wall times the partition reads"
fi
if ! recorder_output="$(bash "${SCRIPT_DIR}/shard-timing.sh" --self-test 2>&1)"; then
  printf '%s\n' "$recorder_output" >&2
  gate_fail "shard-timing.sh self-test failed: $(self_test_failure_line "$recorder_output")"
fi
if ! recorder_output="$(bash "${SCRIPT_DIR}/shard-weights.sh" --self-test 2>&1)"; then
  printf '%s\n' "$recorder_output" >&2
  gate_fail "shard-weights.sh self-test failed: $(self_test_failure_line "$recorder_output")"
fi

gate_check "a shard that would own zero test projects must fail instead of running nothing"
# More shards than units: shard 64 owns nothing, and a shard that runs nothing must never look green.
for shard_pass in default de-at; do
  shard_rc=0
  ( CONFIGURATION=Release SHARD_I=64 SHARD_N=64 verify_shard_modules "$shard_pass" ) >/dev/null 2>&1 || shard_rc=$?
  if [ "$shard_rc" -eq 0 ]; then
    gate_fail "shard 64/64 produced a ${shard_pass} module expression for zero projects"
  fi
done

echo "gate-tests: OK"
