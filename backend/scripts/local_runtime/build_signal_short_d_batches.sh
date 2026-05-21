#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.
export APP_ENV="${APP_ENV:-dev}"

BATCH_SIZE="${BATCH_SIZE:-200}"
TOTAL="${TOTAL:-1800}"

OFFSET=0

while [ "$OFFSET" -lt "$TOTAL" ]; do
  echo ""
  echo "============================================================"
  echo "SIGNAL short D batch offset=$OFFSET limit=$BATCH_SIZE"
  echo "============================================================"

  python scripts/build_screener_signal_snapshot.py \
    --mode short \
    --timeframe D \
    --offset "$OFFSET" \
    --limit "$BATCH_SIZE"

  OFFSET=$((OFFSET + BATCH_SIZE))
done
