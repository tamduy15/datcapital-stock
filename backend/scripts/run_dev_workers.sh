#!/usr/bin/env bash
set -e

cd "$(dirname "$0")/.."

export PYTHONPATH=.
export APP_ENV=dev

USER_ID="${1:-cd20556c-4d40-4518-90d1-18118a9cda1d}"

python scripts/dev_worker_runner.py \
  --user-id "$USER_ID" \
  --all-market-limit 0 \
  --all-market-signal-limit 100 \
  --hot-signal-limit 100