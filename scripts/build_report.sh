#!/usr/bin/env bash
# Build the report: docs/report/build/report.md, plus report.pdf when pandoc is installed.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=services/sim/.venv/bin/python
[ -x "$PY" ] || PY=python3
exec "$PY" scripts/build_report.py "$@"
