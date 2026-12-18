#!/bin/sh
# Run against the hosted candidate before promoting it.
set -eu
cd "$(dirname "$0")"
profile=${1:?Provide the Databricks profile}
python regression.py --profile "$profile" --live --semantic --spacing 20
python risk_gate.py --profile "$profile"
