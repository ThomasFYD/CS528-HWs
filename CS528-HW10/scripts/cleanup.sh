#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Keep state in this directory and review the destroy plan before confirming it.
scripts/tf destroy
"${TERRAFORM:-terraform}" state list > report/evidence/state-after.txt
python3 scripts/inventory.py destroyed
