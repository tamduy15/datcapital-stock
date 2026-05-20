#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

pkill -f "probe_dnse_market_ws.py" || true
pkill -f "run_dnse_market_stream.py" || true
pkill -f "run_dnse_market_stream_v2.py" || true
pkill -f "run_dnse_index_stream.py" || true
pkill -f "sync_market_indices_to_redis.py" || true
pkill -f "run_app_realtime_stream.py" || true
pkill -f "run_realtime_mid_d_signal_worker.py" || true

export PYTHONPATH=.

pkill -f "run_watchlist_notification_worker.py" || true

python scripts/run_watchlist_notification_worker.py \
  --interval 30 &
  
python scripts/build_realtime_universe.py \
  --include LPB,VVS,VN30F1M \
  --screener-limit 1200 \
  --ranking-limit 50

python scripts/snapshot_market_quotes_from_vnstock.py \
  --quote-ttl 129600 \
  --snapshot-ttl 129600

pkill -f "sync_dnse_redis_to_market_state_db.py" || true

python scripts/sync_dnse_redis_to_market_state_db.py \
  --loop \
  --interval 2 &
  
python scripts/run_realtime_mid_d_signal_worker.py \
  --symbols-file storage/runtime/realtime_symbols.txt \
  --interval 120 \
  --ttl 600 \
  --quiet &
  
SYMBOLS="$(cat storage/runtime/realtime_symbols.txt)"

if [ -z "$SYMBOLS" ]; then
  echo "No realtime symbols found."
  exit 1
fi

echo "Starting DNSE stream with symbol count:"
python - <<'PY'
from pathlib import Path
symbols = Path("storage/runtime/realtime_symbols.txt").read_text().strip().split(",")
symbols = [s for s in symbols if s]
print(len(symbols))
print(",".join(symbols[:30]))
PY

export PYTHONPATH=../external_dnse_openapi_sdk/python:.

python scripts/run_dnse_market_stream_v2.py \
  --symbols "$SYMBOLS" \
  --ohlc-symbols FPT,HPG,SSI,VIX,MBB,TCB,VND,VIC,LPB,VVS,VNINDEX,VN30,HNX,UPCOM,VN30F1M \
  --indices VNINDEX,VN30,HNX,UPCOM \
  --seconds 0
