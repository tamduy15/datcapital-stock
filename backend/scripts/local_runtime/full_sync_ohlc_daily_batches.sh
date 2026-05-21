#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.
export APP_ENV="${APP_ENV:-dev}"

BATCH_SIZE="${BATCH_SIZE:-100}"
TOTAL="${TOTAL:-1800}"
SLEEP="${SLEEP:-0.05}"

OFFSET=0

while [ "$OFFSET" -lt "$TOTAL" ]; do
  echo ""
  echo "============================================================"
  echo "OHLC D batch offset=$OFFSET limit=$BATCH_SIZE"
  echo "============================================================"

  python scripts/sync_ohlc_history_to_db.py \
    --universe vnstock_listing \
    --listing-source vci \
    --timeframe D \
    --source vci \
    --years 5 \
    --offset "$OFFSET" \
    --limit "$BATCH_SIZE" \
    --skip-existing \
    --min-rows 1000 \
    --sleep "$SLEEP" \
    --max-errors 50

  OFFSET=$((OFFSET + BATCH_SIZE))
done

python scripts/audit_ohlc_db.py
