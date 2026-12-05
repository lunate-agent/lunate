#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "${SCRIPT_DIR}/lib.sh"

cd "${SCRIPT_DIR}/.."

BUDGET_MS="${BUDGET_MS:-150}"
RUNS="${PERF_RUNS:-20}"
WARMUP="${PERF_WARMUP:-3}"
RESULTS_FILE="${PERF_RESULTS:-artifacts/perf.json}"
# The paired comparison (#1077, ADR 0005's second addendum). A reference binary measured beside the head
# turns the gate from an absolute budget into a relative regression: the head fails only when it is more
# than MARGIN_PCT slower than the reference on the same machine, moments apart, so a runner that is slow
# for the length of the job moves both measurements and cancels. The margin starts at 25% and is revisited
# from observed pairs; PERF_REFERENCE_VERSION only names the reference in the report.
MARGIN_PCT="${PERF_MARGIN_PCT:-25}"
REFERENCE_VERSION="${PERF_REFERENCE_VERSION:-}"

BINARY="${1:-}"
REFERENCE="${PERF_REFERENCE:-${2:-}}"
if [ -z "$BINARY" ]; then
  RID="${RID:-$(detect_rid perf)}"
  BINARY="artifacts/publish/${RID}/lunate"
  if [ "${RID#win}" != "$RID" ]; then
    BINARY="${BINARY}.exe"
  fi
fi

mkdir -p "$(dirname "$RESULTS_FILE")"
RESULTS_ABS="$(cd "$(dirname "$RESULTS_FILE")" && pwd)/$(basename "$RESULTS_FILE")"

# hyperfine executes commands through the system shell (sh on Unix, cmd.exe on
# Windows). cmd.exe cannot run POSIX-style relative paths such as ./name, so on
# Windows convert to the absolute Windows path (backslash form) via cygpath.
hyperfine_command() {
  local path
  path="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      if command -v cygpath >/dev/null 2>&1; then
        printf '%s --version' "$(cygpath -w "$path")"
      else
        printf '%s --version' "$path"
      fi
      ;;
    *)
      printf '%s --version' "$path"
      ;;
  esac
}

# Names a failing measurement in the run's check run and its job summary, for the reader a red
# `perf (macos-latest)` sends to the run rather than to the log: GitHub answers "Must have admin
# rights" on a job's log for anyone without a session, while every `::error::` line of a step is in
# the check run's annotations. `perf (macos-latest)` of run 44466042157 failed with nothing but
# "Process completed with exit code 1", so its card could not say whether the floor was 305 ms (the
# shared macOS runner's known noise) or a doubled startup (#950). The measurement is the only thing that
# knows, and `perf.sh` printed it into that log alone.
report_failure() {
  local detail="$1"

  printf '::error::perf: %s\n' "$detail"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf -- '- perf: %s\n' "$detail" >> "$GITHUB_STEP_SUMMARY"
  fi
}

# The information-only half of the comparison: the absolute budget, both floors and both medians reach
# the run's annotations as a notice and the job summary as a line, and neither can fail the step. A
# notice is the level that renders without a session and without accusing the leg.
report_information() {
  local detail="$1"

  printf '::notice::perf: %s\n' "$detail"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf -- '- perf: %s\n' "$detail" >> "$GITHUB_STEP_SUMMARY"
  fi
}

# Every failure the single-binary gate knows about — a breached budget and an unreadable measurement
# alike — is named through here. `STARTUP_BUDGET_ENFORCE=0` is a leg that prints the measurement without
# failing on it (ci.yml's verify matrix, where the shared macOS runner's floor is bimodal); its exit
# status is not the leg's verdict, so it must leave no error annotation on a green job.
annotate_failure() {
  if [ "${STARTUP_BUDGET_ENFORCE:-1}" != "0" ]; then
    report_failure "$1"
  fi
}

# A failure the step always means: named on stderr and in the run's annotations, then the step ends.
fail_step() {
  echo "perf: $1" >&2
  report_failure "$1"
  exit 1
}

# A binary the gate cannot start is a failed measurement, never a pass. The role names the half that
# broke — the head or the reference — so the red is attributable from the run.
preflight() {
  local role="$1" path="$2" detail

  if [ ! -x "$path" ]; then
    detail="${role} binary not found or not executable: ${path}"
    echo "perf: ${detail}" >&2
    if [ "$role" = "reference" ]; then report_failure "$detail"; else annotate_failure "$detail"; fi
    exit 1
  fi
  if ! "$path" --version >/dev/null 2>&1; then
    detail="preflight failed: cannot run '${path} --version' (${role} binary)"
    echo "perf: ${detail}" >&2
    if [ "$role" = "reference" ]; then report_failure "$detail"; else annotate_failure "$detail"; fi
    exit 1
  fi
}

# Startup statistics of one command in a hyperfine JSON: its floor and its median, in whole ms.
# Two JSON shapes are in the wild: hyperfine 2.x writes the statistics under
# .results[].summary.time_wall_clock, 1.x writes .min/.median at the top level. Read whichever the
# installed version wrote — runner images and developer machines drift (the macOS runner already
# carries 2.0.0 while a dev machine can still have 1.20). A shape that fits neither is an error, never
# a silent pass.
timing_of() {
  jq -r --argjson index "${2:-0}" '
    .results[$index] as $result
    | ($result | .min // .summary.time_wall_clock.min // (if .times then (.times | min) else null end)) as $floor
    | ($result | .median // .summary.time_wall_clock.median) as $median
    | if $floor == null or $median == null then
        error("perf: the hyperfine JSON carries no wall-clock timing")
      else
        "\($floor * 1000 | round) \($median * 1000 | round)"
      end
  ' "$1"
}

# One hyperfine measurement of <command> into <results file>; prints "floor median".
measure_startup() {
  hyperfine --warmup "$WARMUP" --runs "$RUNS" --export-json "$2" "$1" >/dev/null
  timing_of "$2"
}

# --- The single-binary gate (the verify legs, the local default) ------------------------------------
# The gate is the FLOOR: the fastest of the runs, printed beside the median for
# context (ADR-0005 addendum, 2026-10-25). Interference on a shared runner only
# ever adds time, so the fastest run estimates what the binary costs and the
# median estimates what the machine was doing; a budget taken on the median was
# reading the runner's thermal and scheduler state (identical code measured 81 to
# 364 ms on macOS legs). A real regression sits on the startup path and moves the
# floor with it, so nothing is hidden by the change.
#
# That asymmetry holds for interference a burst leaves behind, not for a runner
# that is slow for the length of the job: both attempts of the noise policy below
# share one runner, and such a machine misses both (run 45779536055's 362 then
# 305 ms against a 300 ms budget, #1037). That shape is why the dedicated perf leg
# compares against a reference measured beside the head instead (compare_startup).
measure_once() {
  local label="${1:-}" floor median

  read -r floor median <<<"$(measure_startup "$HYPERFINE_CMD" "$RESULTS_ABS" || true)"
  if ! [[ "${floor:-}" =~ ^[0-9]+$ && "${median:-}" =~ ^[0-9]+$ ]]; then
    local detail="could not read the startup measurement (floor='${floor:-}', median='${median:-}'"
    if [ -n "$label" ]; then
      detail="${detail}; ${label}"
    fi
    detail="${detail})"
    echo "perf: ${detail}" >&2
    annotate_failure "$detail"
    exit 1
  fi
  printf 'startup: floor %s ms (median %s ms, budget %s ms%s)\n' \
    "$floor" "$median" "$BUDGET_MS" "${label:+; $label}"
  FLOOR_MS="$floor"
  MEDIAN_MS="$median"
}

# The smaller of two whole numbers, for reducing a binary's two measurements to its quietest reading.
min_of() {
  if [ "$1" -le "$2" ]; then
    printf '%s' "$1"
  else
    printf '%s' "$2"
  fi
}

# The head's signed change against the reference, in whole percent, for the reader.
ratio_of() {
  awk -v head="$1" -v reference="$2" 'BEGIN { printf "%+d", (head - reference) * 100 / reference }'
}

# Whether the head is over the margin. Exact integer arithmetic, not the rounded percentage above:
# the verdict must not move by a point of rounding at the margin's edge.
over_margin() {
  awk -v head="$1" -v reference="$2" -v margin="$3" \
    'BEGIN { exit !(head * 100 > reference * (100 + margin)) }'
}

# One labelled measurement: prints its line, leaves the numbers in FLOOR_MS and MEDIAN_MS, and fails the
# step — naming the pass and the unread numbers — when the JSON carries no timing.
measure_labelled() {
  local label="$1" floor median detail

  read -r floor median <<<"$(measure_startup "$2" "$3" || true)"
  if ! [[ "${floor:-}" =~ ^[0-9]+$ && "${median:-}" =~ ^[0-9]+$ ]]; then
    detail="could not read the ${label} startup measurement (floor='${floor:-}', median='${median:-}')"
    fail_step "$detail"
  fi
  printf 'startup: %s floor %s ms (median %s ms)\n' "$label" "$floor" "$median"
  FLOOR_MS="$floor"
  MEDIAN_MS="$median"
}

# --- The paired comparison (the dedicated perf leg, #1077) -----------------------------------------
# The head is measured against the newest published release's binary, in the same job, on the same
# runner. The method is fixed here and in CONTRIBUTING's perf triage, not left to the job's prose:
#
#   * each binary is measured by one hyperfine invocation — 3 warmups, 20 runs — the same method the
#     single-binary gate uses;
#   * the order is release, head, head, release: each binary is measured once before and once after the
#     other, so every head pass has a release pass beside it;
#   * each binary's floor is the faster of its two measurements and its median the lower of the two,
#     because interference only ever adds time;
#   * the gate is measured in BOTH orders: the step fails only when the head is over the margin
#     against the release pass measured after it AND against the release pass measured before it. A
#     runner that gets busier or quieter across the four passes lands in one order and not the other,
#     which is what run 47501549878 measured on unchanged code — head floors 216 and 297 ms against
#     release floors 122 and 155 ms, the release's floor always the first, quietest pass (#1101).
#
# There is no retry here: the noise policy exists to separate a burst from a sustained slowdown in one
# measurement on one machine, and the two orders already separate a drift over the window from the
# head's cost. A second pair would only add time to a red.
compare_startup() {
  local reference_name head_floor head_median reference_floor reference_median
  local reference_floor_a reference_floor_b head_floor_a head_floor_b
  local stem ratio ratio_after ratio_before detail verdict

  reference_name="previous release"
  if [ -n "$REFERENCE_VERSION" ]; then
    reference_name="release ${REFERENCE_VERSION}"
  fi
  if ! [[ "$MARGIN_PCT" =~ ^[0-9]+$ ]]; then
    fail_step "PERF_MARGIN_PCT must be a whole percentage, got '${MARGIN_PCT}'"
  fi

  stem="${RESULTS_ABS%.json}"
  measure_labelled "release (first pass)" "$REFERENCE_CMD" "${stem}-release-a.json"
  reference_floor_a="$FLOOR_MS"
  reference_floor="$FLOOR_MS"
  reference_median="$MEDIAN_MS"
  measure_labelled "head (first pass)" "$HYPERFINE_CMD" "${stem}-head-a.json"
  head_floor_a="$FLOOR_MS"
  head_floor="$FLOOR_MS"
  head_median="$MEDIAN_MS"
  measure_labelled "head (second pass)" "$HYPERFINE_CMD" "${stem}-head-b.json"
  head_floor_b="$FLOOR_MS"
  head_floor="$(min_of "$head_floor" "$FLOOR_MS")"
  head_median="$(min_of "$head_median" "$MEDIAN_MS")"
  measure_labelled "release (second pass)" "$REFERENCE_CMD" "${stem}-release-b.json"
  reference_floor_b="$FLOOR_MS"
  reference_floor="$(min_of "$reference_floor" "$FLOOR_MS")"
  reference_median="$(min_of "$reference_median" "$MEDIAN_MS")"

  if [ "$reference_floor" -le 0 ]; then
    fail_step "cannot compare: the ${reference_name} floor measured ${reference_floor} ms"
  fi
  ratio="$(ratio_of "$head_floor" "$reference_floor")"
  # Each head pass against the release pass measured beside it, so a machine that drifts across the
  # four passes cannot land on one side: it inflates one order and deflates the other (#1101).
  ratio_after="$(ratio_of "$head_floor_a" "$reference_floor_a")"
  ratio_before="$(ratio_of "$head_floor_b" "$reference_floor_b")"
  detail="head floor ${head_floor} ms (median ${head_median} ms) vs ${reference_name} floor ${reference_floor} ms (median ${reference_median} ms): ${ratio}%, "
  verdict="(${ratio_after}% after a release pass, ${ratio_before}% before one)"

  if over_margin "$head_floor_a" "$reference_floor_a" "$MARGIN_PCT" &&
    over_margin "$head_floor_b" "$reference_floor_b" "$MARGIN_PCT"; then
    detail="startup regression: ${detail}over the ${MARGIN_PCT}% margin in both measurement orders ${verdict}; absolute budget ${BUDGET_MS} ms (information only)"
    echo "perf: ${detail}" >&2
    report_failure "$detail"
    exit 1
  fi

  if over_margin "$head_floor_a" "$reference_floor_a" "$MARGIN_PCT" ||
    over_margin "$head_floor_b" "$reference_floor_b" "$MARGIN_PCT"; then
    detail="${detail}within the ${MARGIN_PCT}% margin in one measurement order only ${verdict}, which is a machine that drifted across the four passes, not a regression; absolute budget ${BUDGET_MS} ms (information only)"
  else
    detail="${detail}within the ${MARGIN_PCT}% margin in both measurement orders ${verdict}; absolute budget ${BUDGET_MS} ms (information only)"
  fi
  echo "startup: ${detail}"
  report_information "$detail"
}

preflight head "$BINARY"
HYPERFINE_CMD="$(hyperfine_command "$BINARY")"

if [ -z "$REFERENCE" ]; then
  echo "perf: benchmarking: $HYPERFINE_CMD"
  echo "perf: $(hyperfine --version)"

  measure_once

  # Noise policy (ADR-0005): a single budget miss re-runs the measurement once
  # before failing, so a shared-runner noise burst does not redden the gate while
  # a material regression still misses both attempts. The retry separates a burst
  # from a sustained slowdown, not this machine from the tree: a single-binary leg's
  # red is still read against the runner first (ADR 0005), and only a floor over
  # budget with the machine out of the picture is a re-calibration.
  FIRST_FLOOR_MS=""
  if [ "$FLOOR_MS" -gt "$BUDGET_MS" ]; then
    echo "startup floor ${FLOOR_MS} ms exceeds budget ${BUDGET_MS} ms; re-running once (noise policy)"
    FIRST_FLOOR_MS="$FLOOR_MS"
    measure_once retry
  fi

  if [ "$FLOOR_MS" -gt "$BUDGET_MS" ]; then
    breach="startup budget exceeded: fastest of ${RUNS} runs ${FLOOR_MS} ms > ${BUDGET_MS} ms (median ${MEDIAN_MS} ms"
    if [ -n "$FIRST_FLOOR_MS" ]; then
      breach="${breach}; first attempt ${FIRST_FLOOR_MS} ms"
    fi
    breach="${breach})"
    echo "${breach}" >&2
    annotate_failure "${breach}"
    exit 1
  fi
  exit 0
fi

preflight reference "$REFERENCE"
REFERENCE_CMD="$(hyperfine_command "$REFERENCE")"
echo "perf: benchmarking head: $HYPERFINE_CMD"
echo "perf: benchmarking reference: $REFERENCE_CMD"
echo "perf: $(hyperfine --version)"
compare_startup
