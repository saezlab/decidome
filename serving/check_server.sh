#!/usr/bin/env bash
# Check a running decision-model server before a run:   bash serving/check_server.sh <url> <model name>
# (model name: glide's fastino/GLiDE, mammoth-1, or pplx-decider-v1.1's autojev-qwen3.8-27b). Prints /health, asks the
# model card's example (a yes/no and a choice question about one text), then sends a request of about 40,000 tokens,
# which a server with a shorter input limit must refuse with HTTP 422 rather than truncate.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
URL=${1:?give the server URL}
NAME=${2:?give the model name the server answers to}

echo "### health"
curl -sf "$URL/health"
echo
echo "### the model card's example"
curl -sf "$URL/v1/systemone" -H 'content-type: application/json' -d '{
  "model": "'"$NAME"'",
  "state": "I was charged twice this month, please refund one of them.",
  "questions": {
    "refund": {"type": "noul", "instructions": "Is the customer asking for a refund?"},
    "team": {"type": "choice", "instructions": "Which team should handle this?",
             "criteria": {"billing": "Charges, refunds, invoices", "technical": "App or site faults", "fraud": "Suspected unauthorised use"}}
  }}'
echo
echo "### a request of about 40,000 tokens (a short-limit server must answer 422, not truncate)"
URL=$URL NAME=$NAME "$PYTHON" - <<'PY'
import json, os, urllib.error, urllib.request
body = json.dumps({"model": os.environ["NAME"], "state": {"text": "word " * 40000},
                   "questions": {"q": {"type": "noul", "instructions": "Is this about words?"}}}).encode()
request = urllib.request.Request(os.environ["URL"] + "/v1/systemone", data=body, headers={"Content-Type": "application/json"})
try:
    print("answered:", urllib.request.urlopen(request, timeout=300).read()[:300])
except urllib.error.HTTPError as error:
    print(error.code, error.read().decode()[:300])
PY
