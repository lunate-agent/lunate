#!/usr/bin/env bash
# Records the wall time of each test project a verify shard ran, and folds a lane's records into the
# weight table the shard partition reads (#789).
#
# Usage:
#   shard-weights.sh record --rid <rid> --shard <i> --shard-count <n> --pass <default|de-at> \
#     [--out-dir <dir>] < pass-output.log
#   shard-weights.sh weights --from <dir> [--table <file>] [--out <file>] [--primary <seconds>]
#   shard-weights.sh --self-test
#
# `record` reads the test platform's own per-module summary out of one culture pass of a gate run -
# `<path>/<Name>.Tests.dll (net11.0|arm64) passed [+N/x0/?M] (3s 445ms)` - and writes one JSON line per
# project to <out-dir>/verify-<rid>-<shard>-of-<count>-<pass>-projects.jsonl, beside the shard's own
# wall-time record (scripts/shard-timing.sh). The culture pass is part of the name because a shard runs
# both of them: one file per (shard, pass) keeps both records, and the fold takes the slower.
#
# `weights` reads every shard's project records and shard records in a directory and prints the weight
# table scripts/verify-shard-weights.tsv: one row per test project with the SLOWER of its two recorded
# culture passes, plus the `#primary` row with the longest non-test time shard 1 recorded. The
# partition keeps every project whole, so that one row is the project's weight for both passes. Rows
# the run did not cover keep their value from --table, so a one-shard refresh cannot drop the other
# shards' projects.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SELF="${SCRIPT_DIR}/$(basename "${BASH_SOURCE[0]}")"
TABLE="${SCRIPT_DIR}/verify-shard-weights.tsv"

# strip_ansi, so a colored pass output parses the same as a plain one.
. "${SCRIPT_DIR}/lib.sh"

fail() {
  printf 'shard-weights: %s\n' "$1" >&2
  exit 2
}

TAB="$(printf '\t')"

# The weight table's own text, so a refresh regenerates the file a reviewer reads rather than a bare
# list of numbers. The scope line names the lane a fold wrote for, because a table holding several
# lanes' rows is read row by row and a reviewer has to know which numbers are whose.
table_preamble() {
  local source="$1" recorded="$2" lane="${3:-}"
  cat <<EOF
# Lunate verify shard weights - the recorded wall time of ONE culture pass of each \`lunate.slnx\`
# test project, in seconds, plus the \`#primary\` row: the wall time shard 1 spends on its non-test
# steps (tools, build, publish, startup budget, install/tool/extension roundtrips, the two
# Category=Perf budgets). scripts/test-parallel.sh reads this file and nothing else to partition the
# test phase: one unit per test project, both culture passes together, placed largest recorded weight
# first into the least-loaded shard. The process-bound half of the Coding suite is its own project,
# Lunate.Coding.Process.Tests, so a shard never carries the whole slow suite (#789).
#
# A row may name the lane it was recorded on: \`<project>@<rid>\` or \`#primary@<rid>\`. A lane
# partitions from its own rows where the table has them and from the lane-agnostic rows otherwise, so
# one lane's measurement never plans another lane (#1064).
#
# A project with no row here is partitioned at the default weight (VERIFY_SHARD_DEFAULT_WEIGHT), so
# adding a test project does not fail the gate; a row naming a project lunate.slnx no longer has fails
# scripts/gate-tests.sh, so a rename or a deletion is what asks for a refresh.
#
# Refresh from a real run's artifacts - the per-project records a gate run writes beside its shard
# record - rather than by estimating. The fold writes the rows of the lane its records name, so it
# moves that lane and no other:
#   scripts/shard-weights.sh weights --from <dir holding verify-timing artifacts> \\
#     --out scripts/verify-shard-weights.tsv
#
# Recorded from $source on $recorded.
# Scope of this refresh: ${lane:-every lane, lane-agnostic rows}.
EOF
}

# Milliseconds of a test platform duration ("799ms", "3s 445ms", "1m 2s 7ms"). The runner zero-pads
# its milliseconds ("095ms", "1m 02s 001ms") and bash arithmetic reads a leading zero as octal, where
# "095" is not a number at all, so every field is read base-10 (#1043).
parse_ms() {
  local value="$1" ms=0 unit
  while [ -n "$value" ]; do
    case "$value" in
      *m' '*)
        unit="${value%%m *}"
        ms=$((ms + 10#$unit * 60000))
        value="${value#*m }"
        ;;
      *s' '*)
        unit="${value%%s *}"
        ms=$((ms + 10#$unit * 1000))
        value="${value#*s }"
        ;;
      *ms)
        unit="${value%ms}"
        ms=$((ms + 10#$unit))
        value=""
        ;;
      *) value="" ;;
    esac
  done
  printf '%s\n' "$ms"
}

record() {
  local rid="" shard="" shard_count="" pass="" out_dir="artifacts/verify-timing"
  while [ $# -gt 0 ]; do
    case "$1" in
      --rid)
        rid="${2:-}"
        shift 2
        ;;
      --shard)
        shard="${2:-}"
        shift 2
        ;;
      --shard-count)
        shard_count="${2:-}"
        shift 2
        ;;
      --pass)
        pass="${2:-}"
        shift 2
        ;;
      --out-dir)
        out_dir="${2:-}"
        shift 2
        ;;
      --*)
        fail "unknown argument '$1' (usage: shard-weights.sh record --rid <rid> --shard <i> --shard-count <n> --pass <default|de-at> [--out-dir <dir>])"
        ;;
      *)
        fail "unexpected argument '$1'"
        ;;
    esac
  done

  case "$rid" in
    "" | *[!A-Za-z0-9._-]*) fail "--rid must name a runtime identifier, got '$rid'" ;;
  esac
  case "$pass" in
    default | de-at) ;;
    *) fail "--pass must be default or de-at, got '$pass'" ;;
  esac
  case "$shard" in
    "" | *[!0-9]*) fail "--shard must be a positive integer, got '$shard'" ;;
  esac
  case "$shard_count" in
    "" | *[!0-9]*) fail "--shard-count must be a positive integer, got '$shard_count'" ;;
  esac
  if [ "$shard" -lt 1 ] || [ "$shard_count" -lt 1 ] || [ "$shard" -gt "$shard_count" ]; then
    fail "shard ${shard}/${shard_count} is not a reachable shard"
  fi

  # The summary block repeats each module line with leading spaces, so the same module can appear
  # twice: the last value per project wins and the records are sorted by project, which keeps the file
  # stable across runs. Three shapes have to survive the parse, and all three are why a record went
  # missing in CI before (#1043):
  #   * the runner colors its output when it believes it is on CI (`GITHUB_ACTIONS=true`), escapes and
  #     all, even with the pass redirected to a file, so the escapes come off first - they sit after
  #     the duration, and a parser that keeps them matches no line at all;
  #   * the verdict word is localized: the de-AT pass prints `erfolgreich`/`fehlgeschlagen`, so the
  #     match is anchored on the module path and the trailing duration, never on `passed`;
  #   * a failed module carries `failed with N error(s)` between the framework tag and the duration,
  #     which is why the duration, not the verdict, is what identifies a result line.
  local parsed
  parsed="$(strip_ansi | awk -v root="${PWD}/" '
    # The module path and the shell PWD can differ by a run of slashes: the macOS TMPDIR ends
    # with one, so a fixture under it carries `.../T//lunate-...` while bash sets PWD to
    # `.../T/lunate-...`. A literal prefix comparison then stripped nothing and every project was
    # recorded as an absolute path, which is why this self-test failed on the macOS runner alone
    # (#1058). A Windows runner writes the module path with backslashes while its PWD uses forward
    # ones, so the same comparison stripped nothing and `sub(/\/bin\/.*/)` matched nothing either:
    # every project was recorded as the absolute dll path, doubled (#1064). Both paths are folded
    # to forward slashes here; compare the two with their slash runs collapsed.
    function squeeze(path) {
      gsub(/\\/, "/", path)
      while (sub(/\/\//, "/", path)) { }
      return path
    }
    BEGIN { root = squeeze(root) }
    /\.dll \(/ {
      line = $0
      if (match(line, /\(([0-9]+m )?([0-9]+s )?[0-9]+ms\)[[:space:]]*$/) == 0) {
        next
      }
      duration = substr(line, RSTART + 1, RLENGTH - 2)
      module = line
      sub(/ \(.*/, "", module)
      sub(/^[[:space:]]+/, "", module)
      module = squeeze(module)
      if (index(module, root) == 1) {
        module = substr(module, length(root) + 1)
      }
      project = module
      sub(/\/bin\/.*/, "", project)
      name = project
      sub(/.*\//, "", name)
      duration_by_project[project "/" name ".csproj"] = duration
    }
    END {
      for (project in duration_by_project) {
        print project "\t" duration_by_project[project]
      }
    }' | LC_ALL=C sort)"

  if [ -z "$parsed" ]; then
    fail "no per-module result found in the ${pass} pass output - the test platform summary changed shape? (see the header)"
  fi

  mkdir -p "$out_dir"
  local file="${out_dir}/verify-${rid}-${shard}-of-${shard_count}-${pass}-projects.jsonl"
  : >"$file"
  local project duration ms seconds count=0
  while IFS="$TAB" read -r project duration; do
    ms="$(parse_ms "$duration")"
    seconds=$(((ms + 999) / 1000))
    printf '{"rid":"%s","shard":%s,"shard_count":%s,"pass":"%s","project":"%s","seconds":%s}\n' \
      "$rid" "$shard" "$shard_count" "$pass" "$project" "$seconds" >>"$file"
    count=$((count + 1))
  done <<<"$parsed"
  printf 'shard-weights: wrote %s (%s projects, %s pass)\n' "$file" "$count" "$pass"
}

# The test projects lunate.slnx declares, in the solution's spelling.
weights_test_projects() {
  sed -n 's:.*<Project Path="\([^"]*\.Tests\.csproj\)" />.*:\1:p' "${SCRIPT_DIR}/../lunate.slnx" |
    tr '\\' '/' | LC_ALL=C sort
}

# The project row a record names, as lunate.slnx spells it. `record` writes the project relative to
# the checkout, but a Windows leg that ran the recorder before the path handling was normalized wrote
# the module's absolute path twice (`<...>\X.dll/<...>\X.dll.csproj`), which no table row can name and
# which the stale-row check would fail. The solution's own project list is what turns a recorded path
# into a row: a fold must not invent one from a single runner's filesystem, and a record naming no
# project is left as written so the gate reports it (#1064).
weights_project_key() {
  local key="$1" project dll
  key="${key//\\//}"
  case "$key" in
    *.dll.csproj)
      dll="${key%/*}"
      case "$dll" in
        */bin/*)
          key="${dll%%/bin/*}"
          key="${key}/${key##*/}.csproj"
          ;;
      esac
      ;;
  esac
  while IFS= read -r project; do
    case "$key" in
      "$project" | *"/$project")
        printf '%s\n' "$project"
        return 0
        ;;
    esac
  done < <(weights_test_projects)
  printf '%s\n' "$key"
}

weights() {
  local from="" table="$TABLE" out="" primary=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --from)
        from="${2:-}"
        shift 2
        ;;
      --table)
        table="${2:-}"
        shift 2
        ;;
      --out)
        out="${2:-}"
        shift 2
        ;;
      --primary)
        primary="${2:-}"
        shift 2
        ;;
      --*)
        fail "unknown argument '$1' (usage: shard-weights.sh weights --from <dir> [--table <file>] [--out <file>] [--primary <seconds>])"
        ;;
      *)
        fail "unexpected argument '$1'"
        ;;
    esac
  done
  if [ -z "$from" ] || [ ! -d "$from" ]; then
    fail "--from must name the directory holding a run's verify-timing artifacts"
  fi
  case "${primary:-0}" in
    *[!0-9]*) fail "--primary must be a non-negative integer, got '$primary'" ;;
  esac

  # Recorded project weights: the slower of the two culture passes wins, because the partition has to
  # compensate for the pass that hurts. Every record names the lane its run measured, and a fold
  # writes that lane's rows: a directory whose records name two lanes is refused rather than merged,
  # because one row scope holding two lanes' numbers is exactly the bug this fold removes (#1064).
  local recorded="" recorded_lanes="" lane="" lane_count=0 lane_name
  if compgen -G "${from}/*-projects.jsonl" >/dev/null; then
    recorded="$(cat "${from}"/*-projects.jsonl |
      sed -n 's/.*"project":"\([^"]*\)","seconds":\([0-9][0-9]*\).*/\1\t\2/p' |
      while IFS="$TAB" read -r key value; do
        printf '%s\t%s\n' "$(weights_project_key "$key")" "$value"
      done)"
    recorded_lanes="$(cat "${from}"/*-projects.jsonl |
      sed -n 's/.*"rid":"\([^"]*\)".*/\1/p' | LC_ALL=C sort -u)"
  fi
  if [ -z "$recorded" ]; then
    fail "no per-project records under $from — was the run sharded by scripts/verify.sh with scripts/test-parallel.sh?"
  fi
  while IFS= read -r lane_name; do
    [ -n "$lane_name" ] || continue
    lane="$lane_name"
    lane_count=$((lane_count + 1))
  done <<EOF
${recorded_lanes}
EOF
  if [ "$lane_count" -gt 1 ]; then
    fail "the records under $from name more than one lane ($(printf '%s' "$recorded_lanes" | tr '\n' ' ')); fold one lane's artifacts at a time so a lane's rows never mix another lane's numbers"
  fi
  local suffix=""
  if [ -n "$lane" ]; then
    suffix="@${lane}"
    recorded="$(printf '%s\n' "$recorded" | awk -F"$TAB" -v suffix="$suffix" '{ print $1 suffix "\t" $2 }')"
  fi

  # The recorded non-test time of shard 1, from the shard records that passed. Only a green shard's
  # split between test and non-test time means anything.
  local recorded_primary=""
  if compgen -G "${from}/verify-*-of-*.json" >/dev/null; then
    recorded_primary="$(grep -h '"exit_status":0' "${from}"/verify-*-of-*.json 2>/dev/null |
      sed -n 's/.*"primary":\([0-9][0-9]*\).*/\1/p' | LC_ALL=C sort -n | tail -n 1 || true)"
  fi
  if [ -z "$primary" ]; then
    primary="${recorded_primary:-}"
  fi
  if [ -z "$primary" ] && [ -n "$suffix" ]; then
    primary="$(sed -n "s/^#primary${suffix}${TAB}\([0-9][0-9]*\)\$/\1/p" "$table" 2>/dev/null | head -n 1 || true)"
  fi
  if [ -z "$primary" ]; then
    primary="$(sed -n "s/^#primary${TAB}\([0-9][0-9]*\)\$/\1/p" "$table" 2>/dev/null | head -n 1 || true)"
  fi
  if [ -z "$primary" ]; then
    fail "no recorded non-test time: pass --primary <seconds> or keep a #primary row in $table"
  fi

  # Merge: recorded values win, rows the run did not cover keep the table's value in the scope they
  # were in, and the lane's own `#primary` row is re-rendered from the fold's value. Every other
  # lane's rows - including its `#primary@<rid>` row - are carried over untouched, which is what makes
  # a fold move one lane and no other.
  local old_rows=""
  if [ -f "$table" ]; then
    old_rows="$(grep -E "^[^[:space:]]+${TAB}[0-9]+\$" "$table" | grep -v -F "#primary${suffix}${TAB}" || true)"
  fi
  local merged
  merged="$(
    {
      printf '%s\n' "$old_rows"
      printf '%s\n' "$recorded"
    } | grep -v '^[[:space:]]*$' | LC_ALL=C sort -t"$TAB" -k1,1 -k2,2nr |
      awk -F'\t' '$1 != last { print; last = $1 }'
  )"

  local rendered
  rendered="$(
    table_preamble "the verify-timing records under $from" "$(date +%Y-%m-%d)" "$lane"
    printf '#primary%s%s%s\n' "$suffix" "$TAB" "$primary"
    printf '%s\n' "$merged"
  )"

  if [ -n "$out" ]; then
    printf '%s\n' "$rendered" >"$out"
    printf 'shard-weights: wrote %s (%s project rows for %s, #primary%s %ss)\n' \
      "$out" "$(printf '%s\n' "$merged" | grep -c . || true)" \
      "${lane:-every lane}" "$suffix" "$primary"
  else
    printf '%s\n' "$rendered"
  fi
}

_self_case() {
  local name="$1" expected="$2"
  shift 2
  local status=0
  "$@" >/dev/null 2>&1 || status=$?
  if [ "$status" -eq "$expected" ]; then
    return 0
  fi
  printf 'self-test: FAIL: %s: expected exit %s, got %s\n' "$name" "$expected" "$status" >&2
  return 1
}

_self_test_cases() {
  local dir="$1" failures=0 file record out

  local work="${dir}/work/lunate"
  mkdir -p "$work"
  file="${dir}/run.log"
  cat >"$file" <<LOG
Running tests from ${work}/tests/Lunate.Coding.Tests/bin/Release/net11.0/Lunate.Coding.Tests.dll (net11.0|arm64)
  failed Lunate.Coding.Tests.Slow.Child_process_times_out
${work}/tests/Lunate.Coding.Tests/bin/Release/net11.0/Lunate.Coding.Tests.dll (net11.0|arm64) failed [+218/x1/?3] (7m 2s 9ms)
${work}/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll (net11.0|arm64) passed [+481/x0/?10] (3s 445ms)
${work}/tests/Mermaid.Terminal.Tests/bin/Release/net11.0/Mermaid.Terminal.Tests.dll (net11.0|arm64) passed [+72/x0/?0] (799ms)
  ${work}/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll (net11.0|arm64) passed [+481/x0/?10] (3s 445ms)
  total: 772
  duration: 7m 8s
LOG
  if ! (cd "$work" && bash "$SELF" record --rid linux-x64 --shard 2 --shard-count 4 --pass default \
    --out-dir "${dir}/out" <"$file" >/dev/null); then
    printf 'self-test: FAIL: a readable pass output was rejected\n' >&2
    return 1
  fi
  record="${dir}/out/verify-linux-x64-2-of-4-default-projects.jsonl"
  if [ ! -f "$record" ]; then
    printf 'self-test: FAIL: record wrote no per-project file\n' >&2
    return 1
  fi
  if ! grep -Fq '{"rid":"linux-x64","shard":2,"shard_count":4,"pass":"default","project":"tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj","seconds":423}' "$record"; then
    printf 'self-test: FAIL: a duration was not recorded in seconds: %s\n' "$(cat "$record")" >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq '"project":"tests/Mermaid.Terminal.Tests/Mermaid.Terminal.Tests.csproj","seconds":1' "$record"; then
    printf 'self-test: FAIL: a sub-second module was recorded as zero: %s\n' "$(cat "$record")" >&2
    failures=$((failures + 1))
  fi
  if [ "$(grep -c . "$record")" -ne 3 ]; then
    printf 'self-test: FAIL: the repeated summary line produced a duplicate record: %s\n' "$(cat "$record")" >&2
    failures=$((failures + 1))
  fi

  # macOS's `TMPDIR` ends with a slash, so `mktemp` hands back `.../T//lunate-...` and the fixture
  # path carries `//` while the shell's `PWD`, set on `cd`, does not. The recorder compared the two
  # literally, stored every project as an absolute path, and failed six checks on the macOS runner
  # and nowhere else (#1058).
  local work_slashed="${dir}/work-slashed/lunate"
  mkdir -p "$work_slashed"
  printf '%s (net11.0|arm64) passed [+9/x0/?0] (1s 500ms)\n' \
    "${dir}//work-slashed/lunate/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll" \
    >"${dir}/slashed.log"
  if ! (cd "$work_slashed" && bash "$SELF" record --rid linux-x64 --shard 1 --shard-count 2 --pass default \
    --out-dir "${dir}/out-slashed" <"${dir}/slashed.log" >/dev/null 2>&1); then
    printf 'self-test: FAIL: a pass output whose path repeats a slash was rejected\n' >&2
    failures=$((failures + 1))
  elif ! grep -Fq '"project":"tests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj","seconds":2' \
    "${dir}/out-slashed/verify-linux-x64-1-of-2-default-projects.jsonl" 2>/dev/null; then
    printf 'self-test: FAIL: a path written with a repeated slash was not stripped to the project: %s\n' \
      "$(cat "${dir}/out-slashed/verify-linux-x64-1-of-2-default-projects.jsonl" 2>/dev/null)" >&2
    failures=$((failures + 1))
  fi

  # A Windows runner writes the module path with backslashes while the shell's PWD uses forward ones,
  # so the root comparison stripped nothing and the `/bin/` cut matched nothing: every project was
  # recorded as the doubled absolute dll path, which is not a project a table row can name. The
  # recorder folds both to forward slashes and records the checkout-relative project (#1064).
  local win_log="${dir}/win.log" win_module
  win_module="${work}/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll"
  printf '%s (net11.0|win-x64) passed [+9/x0/?0] (1s 500ms)\n' \
    "$(printf '%s' "$win_module" | tr '/' '\\')" >"$win_log"
  if ! (cd "$work" && bash "$SELF" record --rid win-x64 --shard 1 --shard-count 4 --pass default \
    --out-dir "${dir}/out-win" <"$win_log" >/dev/null 2>&1); then
    printf 'self-test: FAIL: a Windows-style module path was rejected\n' >&2
    failures=$((failures + 1))
  elif ! grep -Fq '"project":"tests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj","seconds":2' \
    "${dir}/out-win/verify-win-x64-1-of-4-default-projects.jsonl" 2>/dev/null; then
    printf 'self-test: FAIL: a Windows-style module path was not recorded as its project: %s\n' \
      "$(cat "${dir}/out-win/verify-win-x64-1-of-4-default-projects.jsonl" 2>/dev/null)" >&2
    failures=$((failures + 1))
  fi

  # The same shard, its other culture pass: a shard runs both, so each pass gets its own record. The
  # de-AT record must not replace the default one, or the fold can never see the slower pass.
  printf '%s\n' \
    "${work}/tests/Lunate.Coding.Tests/bin/Release/net11.0/Lunate.Coding.Tests.dll (net11.0|arm64) passed [+221/x0/?0] (5m 0s 0ms)" \
    >"${dir}/run2.log"
  if ! (cd "$work" && bash "$SELF" record --rid linux-x64 --shard 2 --shard-count 4 --pass de-at \
    --out-dir "${dir}/out" <"${dir}/run2.log" >/dev/null); then
    printf 'self-test: FAIL: the de-AT pass output was rejected\n' >&2
    return 1
  fi
  if [ ! -f "${dir}/out/verify-linux-x64-2-of-4-de-at-projects.jsonl" ]; then
    printf 'self-test: FAIL: the de-AT pass did not get its own record beside the default pass\n' >&2
    failures=$((failures + 1))
  fi
  records="$(ls "${dir}/out" | grep -c -- '-projects.jsonl$' || true)"
  if [ "$records" -ne 2 ]; then
    printf 'self-test: FAIL: one shard wrote %s project records for its two culture passes\n' "$records" >&2
    failures=$((failures + 1))
  fi

  # The runner colors its output when it knows it is on CI (`GITHUB_ACTIONS=true`), even with the pass
  # redirected to a file, so the module summary line carries escape sequences around the verdict and
  # after the duration. A parser anchored on the duration at the end of the line then matches nothing
  # and no run records a weight; this is the shape that made every CI artifact carry only the shard's
  # own record (#1043).
  printf '\033[m%s (net11.0|arm64) \033[32mpassed\033[m [\033[32m+481\033[m/\033[31mx0\033[m/\033[33m?10\033[m] \033[90m(3s 445ms)\033[m\n' \
    "${work}/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll" >"${dir}/colored.log"
  if ! (cd "$work" && bash "$SELF" record --rid linux-x64 --shard 1 --shard-count 4 --pass default \
    --out-dir "${dir}/out-colored" <"${dir}/colored.log" >/dev/null 2>&1); then
    printf 'self-test: FAIL: a colored pass output was rejected\n' >&2
    failures=$((failures + 1))
  elif ! grep -Fq '"project":"tests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj","seconds":4' \
    "${dir}/out-colored/verify-linux-x64-1-of-4-default-projects.jsonl" 2>/dev/null; then
    printf 'self-test: FAIL: a colored pass output recorded no project weight\n' >&2
    failures=$((failures + 1))
  fi

  # The runner zero-pads its milliseconds (`(095ms)`, `(1m 02s 001ms)`), which bash arithmetic reads as
  # octal: `$((095))` is a syntax error, so a pass whose module ran for a two-or-three-digit number of
  # milliseconds wrote no record at all (#1043). Every unit is read base-10.
  printf '%s (net11.0|arm64) passed [+5/x0/?0] (095ms)\n' \
    "${work}/tests/Mermaid.Terminal.Tests/bin/Release/net11.0/Mermaid.Terminal.Tests.dll" \
    >"${dir}/padded.log"
  printf '%s (net11.0|arm64) passed [+5/x0/?0] (1m 02s 001ms)\n' \
    "${work}/tests/Lunate.Roslyn.Tests/bin/Release/net11.0/Lunate.Roslyn.Tests.dll" \
    >>"${dir}/padded.log"
  if ! (cd "$work" && bash "$SELF" record --rid linux-x64 --shard 3 --shard-count 4 --pass default \
    --out-dir "${dir}/out-padded" <"${dir}/padded.log" >/dev/null 2>&1); then
    printf 'self-test: FAIL: a zero-padded duration broke the parse\n' >&2
    failures=$((failures + 1))
  elif ! grep -Fq '"project":"tests/Lunate.Roslyn.Tests/Lunate.Roslyn.Tests.csproj","seconds":63' \
    "${dir}/out-padded/verify-linux-x64-3-of-4-default-projects.jsonl" 2>/dev/null; then
    printf 'self-test: FAIL: a zero-padded duration was not recorded in seconds\n' >&2
    failures=$((failures + 1))
  fi

  # The verdict word is localized: under LC_ALL=de_AT.UTF-8 the de-AT pass prints `erfolgreich` and
  # `fehlgeschlagen`, so a parse that keys on `passed` records nothing for the pass the fold needs to
  # compare against (#1043).
  printf '%s (net11.0|arm64) erfolgreich [+133/x0/?1] (3m 15s 124ms)\n' \
    "${work}/tests/Lunate.Protocols.Tests/bin/Release/net11.0/Lunate.Protocols.Tests.dll" \
    >"${dir}/deat.log"
  printf '%s (net11.0|arm64) fehlgeschlagen mit 2 Fehlern [+481/x2/?0] (7m 2s 9ms)\n' \
    "${work}/tests/Lunate.Ai.Tests/bin/Release/net11.0/Lunate.Ai.Tests.dll" \
    >>"${dir}/deat.log"
  if ! (cd "$work" && bash "$SELF" record --rid linux-x64 --shard 2 --shard-count 4 --pass de-at \
    --out-dir "${dir}/out-deat" <"${dir}/deat.log" >/dev/null 2>&1); then
    printf 'self-test: FAIL: a localized de-AT pass output was rejected\n' >&2
    failures=$((failures + 1))
  elif ! grep -Fq '"project":"tests/Lunate.Protocols.Tests/Lunate.Protocols.Tests.csproj","seconds":196' \
    "${dir}/out-deat/verify-linux-x64-2-of-4-de-at-projects.jsonl" 2>/dev/null; then
    printf 'self-test: FAIL: a localized de-AT pass recorded no project weight\n' >&2
    failures=$((failures + 1))
  fi
  printf '{"rid":"linux-x64","shard":1,"shard_count":4,"profile":"full","seconds":600,"exit_status":0,"primary":120}\n' \
    >"${dir}/out/verify-linux-x64-1-of-4.json"
  printf '{"rid":"linux-x64","shard":2,"shard_count":4,"profile":"full","seconds":500,"exit_status":1,"primary":999}\n' \
    >"${dir}/out/verify-linux-x64-2-of-4.json"
  printf 'tests/Lunate.Gone.Tests/Lunate.Gone.Tests.csproj\t42\n' >"${dir}/old-table.tsv"
  # A table that already records another lane's pre-load and a shared row for a project this run measured:
  # the fold must write the linux-x64 lane's rows, keep the win-x64 lane's row untouched, and leave the
  # shared row where it is. One lane's refresh may not move another lane (#1064).
  printf '#primary\t110\n#primary@win-x64\t575\ntests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj\t9\n' \
    >>"${dir}/old-table.tsv"

  out="${dir}/weights.tsv"
  if ! bash "$SELF" weights --from "${dir}/out" --table "${dir}/old-table.tsv" --out "$out" >/dev/null; then
    printf 'self-test: FAIL: weights refused a readable artifact directory\n' >&2
    return 1
  fi
  if ! grep -Fq "#primary@linux-x64${TAB}120" "$out"; then
    printf 'self-test: FAIL: the recorded non-test time of the green shard was not written into its lane: %s\n' "$(head -20 "$out")" >&2
    failures=$((failures + 1))
  fi
  if ! grep -q "^tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj@linux-x64${TAB}423$" "$out"; then
    printf 'self-test: FAIL: the slower culture pass did not win, or the row was not written into its lane\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "Lunate.Ai.Tests.csproj@linux-x64${TAB}4" "$out"; then
    printf 'self-test: FAIL: a project only the default pass ran is missing\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "Lunate.Gone.Tests.csproj${TAB}42" "$out"; then
    printf 'self-test: FAIL: a row the run did not cover was dropped\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "#primary@win-x64${TAB}575" "$out"; then
    printf 'self-test: FAIL: another lane\x27s recorded pre-load was dropped by this lane\x27s fold\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "#primary${TAB}110" "$out"; then
    printf 'self-test: FAIL: the lane-agnostic pre-load was dropped by a lane-scoped fold\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "Lunate.Ai.Tests.csproj${TAB}9" "$out"; then
    printf 'self-test: FAIL: the lane-agnostic row of a project this lane measured was replaced by the lane\x27s value\n' >&2
    failures=$((failures + 1))
  fi
  if ! grep -Fq "Scope of this refresh: linux-x64." "$out"; then
    printf 'self-test: FAIL: the fold did not name the lane it wrote for: %s\n' "$(grep 'Scope of this refresh' "$out" || true)" >&2
    failures=$((failures + 1))
  fi
  if grep -q "^#primary@linux-x64${TAB}120$" "$out" &&
    [ "$(grep -c "^#primary${TAB}" "$out")" -ne 1 ]; then
    printf 'self-test: FAIL: the fold wrote more than one lane-agnostic #primary row\n' >&2
    failures=$((failures + 1))
  fi

  # A record from a Windows leg that ran the recorder before the module path was normalized names the
  # absolute dll path twice. The fold reads that shape back to the project lunate.slnx has: writing it
  # as written would put an absolute path in the table, which the stale-row check fails (#1064).
  mkdir -p "${dir}/win-records"
  printf '%s\n' \
    '{"rid":"win-x64","shard":1,"shard_count":4,"pass":"default","project":"D:\a\lunate\lunate\tests\Lunate.Ai.Tests\bin\Release\net11.0\Lunate.Ai.Tests.dll/D:\a\lunate\lunate\tests\Lunate.Ai.Tests\bin\Release\net11.0\Lunate.Ai.Tests.dll.csproj","seconds":7}' \
    >"${dir}/win-records/verify-win-x64-1-of-4-default-projects.jsonl"
  if ! bash "$SELF" weights --from "${dir}/win-records" --table "${dir}/old-table.tsv" \
    --out "${dir}/win-weights.tsv" >/dev/null 2>&1; then
    printf 'self-test: FAIL: the fold rejected a Windows record\n' >&2
    failures=$((failures + 1))
  elif ! grep -q "^tests/Lunate.Ai.Tests/Lunate.Ai.Tests.csproj@win-x64${TAB}7$" "${dir}/win-weights.tsv"; then
    printf 'self-test: FAIL: a Windows record was not folded onto the solution project: %s\n' \
      "$(grep '@win-x64' "${dir}/win-weights.tsv" 2>/dev/null || true)" >&2
    failures=$((failures + 1))
  elif grep -q '^[A-Za-z]:' "${dir}/win-weights.tsv"; then
    printf 'self-test: FAIL: the fold wrote a runner absolute path as a weight row\n' >&2
    failures=$((failures + 1))
  fi

  # Two lanes in one directory is refused: merging them into one row scope is the bug this fold exists
  # to remove, and a table cannot say which lane a merged number belonged to.
  mkdir -p "${dir}/mixed"
  cp "${dir}/out/"*-projects.jsonl "${dir}/mixed/"
  sed 's/"rid":"linux-x64"/"rid":"win-x64"/' "${dir}/out/verify-linux-x64-2-of-4-de-at-projects.jsonl" \
    >"${dir}/mixed/verify-win-x64-2-of-4-de-at-projects.jsonl"
  _self_case "a directory recording two lanes is refused" 2 \
    bash "$SELF" weights --from "${dir}/mixed" --table "${dir}/old-table.tsv" || failures=$((failures + 1))

  mkdir -p "${dir}/empty"
  _self_case "an empty artifact directory is refused" 2 \
    bash "$SELF" weights --from "${dir}/empty" || failures=$((failures + 1))
  _self_case "a missing artifact directory is refused" 2 \
    bash "$SELF" weights --from "${dir}/absent" || failures=$((failures + 1))
  _self_case "a non-numeric primary weight is refused" 2 \
    bash "$SELF" weights --from "${dir}/out" --primary slow || failures=$((failures + 1))
  _self_case "an unknown culture pass is refused" 2 \
    bash "$SELF" record --rid linux-x64 --shard 1 --shard-count 4 --pass german <"$file" \
    || failures=$((failures + 1))
  _self_case "output without a module summary is refused" 2 \
    bash -c "printf 'total: 0\\n' | bash \"$SELF\" record --rid linux-x64 --shard 1 --shard-count 4 --pass default" \
    || failures=$((failures + 1))
  _self_case "an unreachable shard is refused" 2 \
    bash "$SELF" record --rid linux-x64 --shard 5 --shard-count 4 --pass default <"$file" \
    || failures=$((failures + 1))

  return "$failures"
}

self_test() {
  local dir failures=0 base
  # The trailing slash macOS puts on `TMPDIR` (`/var/folders/.../T/`) would otherwise reach the
  # fixture as a `//` that `PWD` does not carry (#1058).
  base="${TMPDIR:-/tmp}"
  dir="$(mktemp -d "${base%/}/lunate-shard-weights.XXXXXX")"
  _self_test_cases "$dir" || failures=$?
  rm -rf "$dir"
  if [ "$failures" -ne 0 ]; then
    printf 'self-test: FAIL: %s check(s) failed\n' "$failures" >&2
    return 1
  fi
  echo "self-test: OK"
}

if [ "${1:-}" = "--self-test" ]; then
  self_test
  exit $?
fi

case "${1:-}" in
  record)
    shift
    record "$@"
    ;;
  weights)
    shift
    weights "$@"
    ;;
  *)
    fail "expected 'record', 'weights' or '--self-test' (see the header for usage)"
    ;;
esac
