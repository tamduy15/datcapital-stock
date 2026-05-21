#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend
source .venv/bin/activate

export PYTHONPATH=.

echo "== Stop old runtime processes =="
pkill -f "probe_dnse_market_ws.py" || true
pkill -f "run_dnse_market_stream.py" || true
pkill -f "run_dnse_market_stream_v2.py" || true
pkill -f "run_dnse_index_stream.py" || true
pkill -f "sync_market_indices_to_redis.py" || true
pkill -f "run_app_realtime_stream.py" || true
pkill -f "sync_dnse_redis_to_market_state_db.py" || true
pkill -f "run_realtime_mid_d_signal_worker.py" || true
pkill -f "run_watchlist_notification_worker.py" || true
pkill -f "run_market_notification_worker.py" || true

echo "== Ensure signal runtime schema =="
python scripts/ensure_signal_runtime_schema.py

echo "== Build runtime universe =="
python scripts/build_runtime_universe.py \
  --screener-limit 1200 \
  --priority-liquid-limit 120 \
  --top-mover-limit 120 \
  --recent-signal-limit 300

echo "== Snapshot quote baseline from Vnstock =="
python scripts/snapshot_market_quotes_from_vnstock.py \
  --quote-ttl 129600 \
  --snapshot-ttl 129600

echo "== Start Redis -> DB sync worker =="
python scripts/sync_dnse_redis_to_market_state_db.py \
  --loop \
  --interval 2 &

echo "== Start priority signal worker =="
python scripts/run_realtime_mid_d_signal_worker.py \
  --symbols-file storage/runtime/priority_symbols.txt \
  --interval 20 \
  --ttl 900 \
  --quiet &

echo "== Start background signal worker =="
python scripts/run_realtime_mid_d_signal_worker.py \
  --symbols-file storage/runtime/realtime_symbols.txt \
  --interval 180 \
  --ttl 1200 \
  --quiet &

echo "== Start notification worker =="
python scripts/run_watchlist_notification_worker.py \
  --interval 30 &

echo "== Start market notification worker =="
python scripts/run_market_notification_worker.py \
  --interval 120 &
  
SYMBOLS="$(cat storage/runtime/realtime_symbols.txt)"
OHLC_SYMBOLS="$(cat storage/runtime/ohlc_symbols.txt)"
INDICES="$(cat storage/runtime/index_symbols.txt)"

if [ -z "$SYMBOLS" ]; then
  echo "No realtime symbols found."
  exit 1
fi

echo "== Runtime counts =="
python - <<'PY'
from pathlib import Path

for name in ["priority_symbols", "realtime_symbols", "ohlc_symbols", "index_symbols"]:
    path = Path(f"storage/runtime/{name}.txt")
    text = path.read_text(encoding="utf-8").strip() if path.exists() else ""
    symbols = [s for s in text.split(",") if s]
    print(name, len(symbols), ",".join(symbols[:30]))
PY

echo "== Start DNSE stream =="
export PYTHONPATH=../external_dnse_openapi_sdk/python:.

python scripts/run_dnse_market_stream_v2.py \
  --symbols "$SYMBOLS" \
  --ohlc-symbols "$OHLC_SYMBOLS" \
  --indices "$INDICES" \
  --seconds 0