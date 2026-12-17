#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Portable CadQuery runner for micro-itx-nas-4.
#
# Usage:
#   ./scripts/run_cq.sh --setup
#   ./scripts/run_cq.sh scripts/generate_3mf.py [args...]
#   CADQUERY_PYTHON=/path/to/venv/bin/python ./scripts/run_cq.sh scripts/generate_step.py
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${REPO_ROOT}/.venv-cq"
PYTHON_BIN="${CADQUERY_PYTHON:-${VENV_DIR}/bin/python}"

if [[ "${1:-}" == "--setup" ]]; then
  echo "Setting up CadQuery virtualenv in ${VENV_DIR} ..."
  PY3="$(command -v python3.12 || command -v python3)"
  "${PY3}" -m venv "${VENV_DIR}"
  "${VENV_DIR}/bin/pip" install --upgrade pip
  "${VENV_DIR}/bin/pip" install -r "${REPO_ROOT}/requirements.txt"
  echo "Done. Run: ./scripts/run_cq.sh scripts/generate_3mf.py"
  exit 0
fi

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Error: CadQuery Python not found at ${PYTHON_BIN}" >&2
  echo "Run './scripts/run_cq.sh --setup' or set CADQUERY_PYTHON=/path/to/venv/bin/python" >&2
  exit 1
fi

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <python-script> [args...]" >&2
  exit 2
fi

exec "${PYTHON_BIN}" "$@"
