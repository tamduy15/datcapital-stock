#!/usr/bin/env bash
set -euo pipefail

cd ~/projects/datcapital-stock/backend

echo "== Stop intraday runtime processes =="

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

echo "== Done =="
