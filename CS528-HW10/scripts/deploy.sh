#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .working report/evidence
tf="${TERRAFORM:-terraform}"
"$tf" init -input=false
"$tf" validate
scripts/tf plan -input=false -out=.working/deploy.tfplan
scripts/tf apply -input=false .working/deploy.tfplan
"$tf" output -json run > report/evidence/deployment.json
"$tf" state list > report/evidence/managed-resources.txt
python3 scripts/inventory.py created
read_value() { python3 -c "import json; print(json.load(open('report/evidence/deployment.json'))['$1'])"; }
gcloud storage cp "gs://$(read_value bucket)/data/0.html" .working/source.html --project="$(read_value project)"
shasum -a 256 .working/source.html > report/evidence/source-sha256.txt
