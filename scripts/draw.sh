#!/usr/bin/env bash
# draw.sh - one-shot wrapper: run the erfigure CLI, then optionally render PNGs.
#
# Usage:
#   ./scripts/draw.sh gen    examples/case1-from-ddl/spec.json -o out/fig.svg
#   ./scripts/draw.sh detail examples/case2-detail/spec.json   -o out/detail.svg
#   ./scripts/draw.sh from-ddl examples/case1-from-ddl/schema.sql \
#                    -c examples/case1-from-ddl/config.json \
#                    -o out/spec.json --svg out/fig.svg
#   ./scripts/draw.sh check  examples/case1-from-ddl/spec.json
#
# Every argument is forwarded verbatim to scripts/erfigure.py, so all
# subcommands and flags from README.md work here too. PNG rendering is
# attempted only for `-o/--out/--svg <something>.svg` arguments, and only if
# node + @resvg/resvg-js are present; otherwise it is skipped silently.
#
# Wrapper-only switch (NOT forwarded):  --no-png   skip PNG rendering

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PYTHON:-python3}"

if ! command -v "$PY" >/dev/null 2>&1; then
  echo "error: python interpreter '$PY' not found. Set PYTHON=python or PYTHON=python3." >&2
  exit 2
fi

# ---- split the wrapper-only switch from arguments destined for the CLI ----
NO_PNG=0
ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --no-png) NO_PNG=1; shift ;;
    *) ARGS+=("$1"); shift ;;
  esac
done

if [ ${#ARGS[@]} -eq 0 ]; then
  echo "usage: ./scripts/draw.sh <erfigure args> [--no-png]" >&2
  echo "example: ./scripts/draw.sh gen examples/case1-from-ddl/spec.json -o out/fig.svg" >&2
  exit 1
fi

export PYTHONIOENCODING=utf-8

echo "== run erfigure =="
"$PY" "$HERE/erfigure.py" "${ARGS[@]}" || exit $?

# ---- optional PNG: only for outputs that are actually SVG ----
if [ "$NO_PNG" -eq 1 ]; then
  exit 0
fi

OUTS=()
prev=""
for a in "${ARGS[@]}"; do
  case "$prev" in
    -o|--out|--svg)
      case "$a" in
        *.svg|*.SVG) OUTS+=("$a") ;;
      esac
      ;;
  esac
  prev="$a"
done

if [ ${#OUTS[@]} -eq 0 ]; then
  exit 0
fi

if command -v node >/dev/null 2>&1; then
  echo "== render PNG (optional) =="
  # Intent: OUTS is an array, each element one path.
  (cd "$HERE" && node render_svg2png.js "${OUTS[@]}") || echo "note: PNG skipped"
else
  echo "== node not found, PNG skipped (SVG is enough) =="
fi
